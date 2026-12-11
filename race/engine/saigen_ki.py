import numpy as np
import pandas as pd

from race.engine.physics import レース統計計算機
from race.engine.predictor import レース再現設定


class レース再現器:
    """予測再現全体の進行を統括するクラス"""

    def __init__(self, 設定: レース再現設定):
        self.設定 = 設定

    def レース再現実行(
        self,
        基本_df: pd.DataFrame,
        区間_df: pd.DataFrame,
    ) -> pd.DataFrame:
        df = 基本_df.copy().reset_index(drop=True)
        出走数_N = len(df)
        df["出走数"] = 出走数_N

        # 期待実力予測値から対数逆変換でAIオッズを復元
        生オッズ_np = np.exp(((100.0 - df["期待実力予測"].clip(1.0, 100.0)) / 99.0) * np.log(200.0))
        仮支持率_np = 1.0 / 生オッズ_np
        AI支持率_np = 仮支持率_np / 仮支持率_np.sum()
        df["AIオッズ"] = (self.設定.控除率掛け目 / AI支持率_np).clip(lower=1.1).round(1)

        総区間数_N = int(df["コーナー数"].max()) + 1

        # レース全体の展開速度揺らぎ（w）と馬ごとの当日の出来揺らぎ（u）
        レース別乱数_w = np.random.uniform(0, 1)
        全体ペース係数_float = (51.0 - 2.0 * レース別乱数_w) / 50.0
        馬別乱数_u = np.random.uniform(0, 1, size=出走数_N)

        区間別着順_list: list[list[int]] = [[] for _ in range(出走数_N)]
        区間別偏差重量_list: list[list[float]] = [[] for _ in range(出走数_N)]

        # 第1区間〜最終区間まで区間偏差重量を並べて通過順位を確定
        最終区間偏差重量_np = np.ones(出走数_N, dtype=float)
        for n in range(1, 総区間数_N + 1):
            現区間_df = 区間_df[区間_df["区間番号"] == n].sort_values("馬識別_Idx")
            区間偏差重量_np = 現区間_df["結果実力予測"].to_numpy(dtype=float)

            # その区間だけの微細な位置取り揺らぎ（0.96倍〜1.04倍）
            区間別乱数_v = np.random.uniform(0, 1, size=出走数_N)

            区間偏差重量_np = (
                区間偏差重量_np
                * (0.95 + 0.10 * 馬別乱数_u)
                * (0.96 + 0.08 * 区間別乱数_v)
            )
            最終区間偏差重量_np = 区間偏差重量_np

            # 曲線係数フィードバック用に平均1.0へ正規化した値も記録
            正規化偏差重量_sr = レース統計計算機.calc_正規化(pd.Series(区間偏差重量_np))
            区間別着順_np = pd.Series(区間偏差重量_np).rank(ascending=False, method="first").to_numpy()

            for idx in range(出走数_N):
                区間別着順_list[idx].append(int(区間別着順_np[idx]))
                区間別偏差重量_list[idx].append(round(float(正規化偏差重量_sr.iloc[idx]), 4))

        df["区間別着順"] = 区間別着順_list
        df["区間別偏差重量"] = 区間別偏差重量_list

        # 最終区間の偏差重量をゴールタイムへ変換
        基準タイム_np = df["予測平均タイム"].to_numpy(dtype=float)
        基準タイム標準偏差_np = df["予測タイム標準偏差"].to_numpy(dtype=float)

        最終結果偏重_std = float(np.std(最終区間偏差重量_np))
        if 最終結果偏重_std == 0.0:
            最終結果偏差値_np = np.full(出走数_N, 50.0)
        else:
            最終結果偏差値_np = (
                50.0 + 10.0 * (最終区間偏差重量_np - np.mean(最終区間偏差重量_np)) / 最終結果偏重_std
            )

        標準化差分_np = (最終結果偏差値_np - 50.0) / 10.0
        補正済差分_np = np.where(
            標準化差分_np >= 0.0,
            np.maximum(0.0, 1.0 + 標準化差分_np) ** self.設定.上位タイム圧縮乗数 - 1.0,
            標準化差分_np * self.設定.下位タイム拡大掛け目,
        )

        df["予測タイム"] = (
            基準タイム_np * 全体ペース係数_float - 補正済差分_np * 基準タイム標準偏差_np
        ).round(3)

        df["予想着順"] = df["予測タイム"].rank(method="min").astype(int)

        # 予想着順で並べ替えたあと、1つ上の行とのタイム差から着差表記を生成
        df = df.sort_values("予想着順").reset_index(drop=True)
        タイム差_sr = df["予測タイム"].diff().fillna(0.0)
        df["着差"] = タイム差_sr.apply(レース統計計算機.calc_着差表記)
        df["予測タイム"] = df["予測タイム"].round(2)

        return df
