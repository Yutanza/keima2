from dataclasses import dataclass
from pathlib import Path

import joblib
import pandas as pd
from django.conf import settings

from race.engine.physics import レース統計計算機, 判定_曲線脚質


# 既定の学習済みモデル格納ディレクトリ
DEFAULT_MODEL_DIR = Path(settings.BASE_DIR) / "gakusyu" / "trained_models"


@dataclass(frozen=True)
class レース再現設定:
    """各種係数および入出力の列項目を管理する設定クラス"""
    控除率掛け目: float = 0.8
    偏差値下限: float = 1.0
    上位タイム圧縮乗数: float = 0.5
    下位タイム拡大掛け目: float = 1.35

    期待_列項目: tuple[str, ...] = (
        "レース種別", "距離", "枠", "年齢", "性別", "馬体重差", "斤量差",
        "天気", "馬場", "周回方向", "コーナー数",
        "出走前曲線係数_序盤", "出走前曲線係数_中盤", "出走前曲線係数_終盤",
    )
    結果_列項目: tuple[str, ...] = (
        "レース種別", "距離", "枠", "年齢", "性別", "馬体重差", "斤量差",
        "天気", "馬場", "周回方向", "コーナー数", "区間番号", "レース進行度",
        "逃げ馬頭数", "先行馬割合", "内枠逃げ馬数", "期待実力値",
        "出走前曲線係数_序盤", "出走前曲線係数_中盤", "出走前曲線係数_終盤",
    )
    レース従属_列項目: tuple[str, ...] = (
        "レース種別", "距離", "天気", "馬場", "周回方向", "コーナー数",
    )
    曲線係数_列項目: tuple[str, ...] = (
        "出走前曲線係数_序盤", "出走前曲線係数_中盤", "出走前曲線係数_終盤",
    )


class レース予測器:
    """学習済みモデルの管理と推論を担当する窓口クラス"""

    def __init__(
        self,
        期待モデルパス: str | Path,
        結果モデルパス: str | Path,
        タイム平均モデルパス: str | Path,
        タイム標準偏差モデルパス: str | Path,
        設定: レース再現設定,
    ):
        self.model_kitai = joblib.load(期待モデルパス)
        self.model_kekka = joblib.load(結果モデルパス)
        self.model_time_mean = joblib.load(タイム平均モデルパス)
        self.model_time_std = joblib.load(タイム標準偏差モデルパス)
        self.設定 = 設定

    def merge_馬技能値(self, race_df: pd.DataFrame, 技能値_df: pd.DataFrame) -> pd.DataFrame:
        """出走表と馬技能値表をレースID・馬番で結合し、技能値と3つの曲線係数を付与する"""
        必要列_list = ["レースID", "馬番", "スピード", "持久力", "勝負根性", *self.設定.曲線係数_列項目]
        不足列_list = [col for col in 必要列_list if col not in 技能値_df.columns]
        if 不足列_list:
            raise ValueError(f"馬技能値データに必須列が不足しています: {不足列_list}")

        結合_df = pd.merge(
            race_df,
            技能値_df[必要列_list],
            on=["レースID", "馬番"],
            how="left",
            validate="one_to_one",
        )
        if 結合_df[["スピード", "持久力", "勝負根性"]].isna().any().any():
            raise ValueError("出走馬に対応する馬技能値が見つからない行があります。")

        for col in self.設定.曲線係数_列項目:
            結合_df[col] = 結合_df[col].fillna(1.0)

        return 結合_df

    def 予測実行(self, race_df: pd.DataFrame, 技能値_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        """1頭1行のレースデータと技能値表を受け取り、(基本_df, 区間_df) を返す"""
        基本_df = self.merge_馬技能値(race_df, 技能値_df).reset_index(drop=True)
        出走数_N = len(基本_df)

        # 3つの技能値の積×100を戦闘力（期待実力値）として算出
        戦闘力_sr = 基本_df["スピード"] * 基本_df["持久力"] * 基本_df["勝負根性"] * 100.0
        基本_df["期待実力値"] = 戦闘力_sr.clip(1.0, 100.0).round(2)

        # 馬の固有曲線係数から脚質を判定し、展開指標へ反映
        固有脚質_sr = 基本_df.apply(
            lambda r: 判定_曲線脚質(
                float(r["出走前曲線係数_序盤"]),
                float(r["出走前曲線係数_中盤"]),
                float(r["出走前曲線係数_終盤"]),
            ),
            axis=1,
        )
        基本_df["脚質"] = 固有脚質_sr

        基本_df["逃げ馬頭数"] = int((固有脚質_sr == 0).sum())
        基本_df["先行馬割合"] = round((固有脚質_sr == 1).sum() / 出走数_N, 4)
        基本_df["内枠逃げ馬数"] = 基本_df["枠"].apply(
            lambda 自枠: int(((基本_df["枠"] < 自枠) & (固有脚質_sr == 0)).sum())
        )

        # レース従属変数からレース全体の基準平均タイムとタイム標準偏差を予測
        X_レース従属 = 基本_df[list(self.設定.レース従属_列項目)].iloc[[0]]
        基本_df["予測平均タイム"] = float(self.model_time_mean.predict(X_レース従属)[0])
        基本_df["予測タイム標準偏差"] = float(self.model_time_std.predict(X_レース従属)[0])

        # 各馬を総区間数（コーナー数 + 1）分に縦展開して区間ごとの偏差重量を予測
        総区間数_N = int(基本_df["コーナー数"].max()) + 1
        展開_list = []
        for 馬識別_Idx, row in 基本_df.iterrows():
            for 区間番号_int in range(1, 総区間数_N + 1):
                新行_dict = row.to_dict()
                新行_dict["馬識別_Idx"] = 馬識別_Idx
                新行_dict["区間番号"] = 区間番号_int
                新行_dict["レース進行度"] = 区間番号_int / 総区間数_N
                展開_list.append(新行_dict)

        区間_df = pd.DataFrame(展開_list)

        X_結果 = 区間_df[list(self.設定.結果_列項目)]
        X_期待 = 基本_df[list(self.設定.期待_列項目)]
        区間_df["結果実力予測"] = self.model_kekka.predict(X_結果)
        基本_df["期待実力予測"] = self.model_kitai.predict(X_期待)

        # 区間番号ごとにレース内平均が1.0になるよう再正規化
        区間_df["結果実力予測"] = 区間_df.groupby("区間番号")["結果実力予測"].transform(
            レース統計計算機.calc_正規化
        )

        return 基本_df, 区間_df


# 作業領域上へ常駐させる予測器実体
_常駐予測器_obj: レース予測器 | None = None


def get_レース予測器(model_dir: Path = DEFAULT_MODEL_DIR) -> レース予測器:
    """学習済みモデルを初回のみ読み込み、以降は作業領域上の実体を再利用する"""
    global _常駐予測器_obj
    if _常駐予測器_obj is None:
        設定_obj = レース再現設定()
        _常駐予測器_obj = レース予測器(
            期待モデルパス=model_dir / "期待実力予測モデル.pkl",
            結果モデルパス=model_dir / "結果実力予測モデル.pkl",
            タイム平均モデルパス=model_dir / "タイム平均予測モデル.pkl",
            タイム標準偏差モデルパス=model_dir / "タイム標準偏差予測モデル.pkl",
            設定=設定_obj,
        )
    return _常駐予測器_obj
