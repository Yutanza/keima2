import pandas as pd
from django.db import transaction

from keima2.race.engine.keisan import (
    calc_単走曲線評価値,
    convert_区分コード,
    方向変換_dict,
    天気変換_dict,
    性別変換_dict,
    種別変換_dict,
    馬場変換_dict,
)
from keima2.race.engine.yosoku_ki import get_レース予測器, レース予測器
from keima2.race.engine.saigen_ki import レース再現器
from race.models import レース, レースTb, 馬


class DB_レース情報変換器:
    """本番DBの実体群から予測器が要求するDataFrame対を構築する"""

    @staticmethod
    def build_DB入力用(
        対象レース_obj: レース, 出走明細_list: list[レースTb]
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        レース種別_int = convert_区分コード(対象レース_obj.レース種別, 種別変換_dict, 既定値_int=1)
        天気_int = convert_区分コード(対象レース_obj.天気, 天気変換_dict, 既定値_int=0)
        馬場_int = convert_区分コード(対象レース_obj.馬場, 馬場変換_dict, 既定値_int=0)
        周回方向_int = convert_区分コード(対象レース_obj.周回方向, 方向変換_dict, 既定値_int=0)

        出走表_rows: list[dict] = []
        技能値_rows: list[dict] = []

        for 明細_obj in 出走明細_list:
            馬_obj = 明細_obj.馬
            性別_int = convert_区分コード(馬_obj.性別, 性別変換_dict, 既定値_int=0)

            出走表_rows.append({
                "レースID": 対象レース_obj.レースID,
                "レースTb_id": 明細_obj.id,
                "馬_id": 馬_obj.id,
                "馬番": 明細_obj.馬番,
                "枠": 明細_obj.枠,
                "レース種別": レース種別_int,
                "距離": 対象レース_obj.距離,
                "年齢": 馬_obj.年齢,
                "性別": 性別_int,
                "馬体重差": 明細_obj.馬体重差,
                "斤量差": 明細_obj.斤量差,
                "天気": 天気_int,
                "馬場": 馬場_int,
                "周回方向": 周回方向_int,
                "コーナー数": 対象レース_obj.コーナー数,
            })

            技能値_rows.append({
                "レースID": 対象レース_obj.レースID,
                "馬番": 明細_obj.馬番,
                "スピード": 馬_obj.スピード,
                "持久力": 馬_obj.持久力,
                "勝負根性": 馬_obj.勝負根性,
                "出走前曲線係数_序盤": 馬_obj.基準曲線係数_序盤,
                "出走前曲線係数_中盤": 馬_obj.基準曲線係数_中盤,
                "出走前曲線係数_終盤": 馬_obj.基準曲線係数_終盤,
            })

        return pd.DataFrame(出走表_rows), pd.DataFrame(技能値_rows)


class レース開催器:
    """単一レースの予測再現からDB結果確定・曲線係数更新までを、不可変処理として実行する"""

    def __init__(self, 予測器: レース予測器 | None = None):
        self.予測器 = 予測器 if 予測器 is not None else get_レース予測器()
        self.再現器 = レース再現器(self.予測器.設定)

    @transaction.atomic
    def 開催_単一レース(self, レースID_str: str) -> pd.DataFrame:
        対象レース_obj = レース.objects.select_for_update().get(レースID=レースID_str)
        if 対象レース_obj.状態 == レース.状態選択肢.終了:
            raise ValueError(f"レースID:{レースID_str} はすでに終了状態です。")

        出走明細_list = list(
            レースTb.objects.select_related("馬")
            .filter(レース=対象レース_obj)
            .order_by("馬番")
        )
        if not 出走明細_list:
            raise ValueError(f"レースID:{レースID_str} に出走馬が登録されていません。")

        # 1. DB実体から推論用DataFrameを構築し、予測と再現を実行
        race_df, 技能値_df = DB_レース情報変換器.build_入力データ(対象レース_obj, 出走明細_list)
        基本_df, 区間_df = self.予測器.予測実行(race_df, 技能値_df)
        結果_df = self.再現器.レース再現実行(基本_df, 区間_df)

        # 2. レースTbと馬の実体へ結果を書き戻す準備
        明細辞書_dict: dict[int, レースTb] = {m.id: m for m in 出走明細_list}
        更新対象明細_list: list[レースTb] = []
        更新対象馬_list: list[馬] = []

        総区間数_N = int(対象レース_obj.コーナー数) + 1
        進行度_list = [round(idx / 総区間数_N, 4) for idx in range(1, 総区間数_N + 1)]
        今回距離_int = int(対象レース_obj.距離)

        for _, row in 結果_df.iterrows():
            明細_obj = 明細辞書_dict[int(row["レースTb_id"])]
            明細_obj.区間着順履歴 = list(row["区間別着順"])
            明細_obj.最終着順 = int(row["予想着順"])
            明細_obj.タイム = float(row["予測タイム"])
            明細_obj.着差 = str(row["着差"])
            明細_obj.単勝オッズ = float(row["AIオッズ"])
            更新対象明細_list.append(明細_obj)

            # 今回の走りから次走用の基準曲線係数を更新
            馬_obj = 明細_obj.馬
            今回評価値_tuple = calc_単走曲線評価値(
                進行度_list=進行度_list,
                偏差重量_list=list(row["区間別偏差重量"]),
            )
            旧出走数_N = 馬_obj.通算出走数
            新出走数_N = 旧出走数_N + 1

            馬_obj.通算平均距離 = round(
                (馬_obj.通算平均距離 * 旧出走数_N + 今回距離_int) / 新出走数_N, 2
            )
            馬_obj.基準曲線係数_序盤 = round(
                (馬_obj.基準曲線係数_序盤 * 旧出走数_N + 今回評価値_tuple[0]) / 新出走数_N, 4
            )
            馬_obj.基準曲線係数_中盤 = round(
                (馬_obj.基準曲線係数_中盤 * 旧出走数_N + 今回評価値_tuple[1]) / 新出走数_N, 4
            )
            馬_obj.基準曲線係数_終盤 = round(
                (馬_obj.基準曲線係数_終盤 * 旧出走数_N + 今回評価値_tuple[2]) / 新出走数_N, 4
            )
            馬_obj.通算出走数 = 新出走数_N
            更新対象馬_list.append(馬_obj)

        # 3. DBへの一括反映とレース状態完了
        レースTb.objects.bulk_update(
            更新対象明細_list,
            fields=["区間着順履歴", "最終着順", "タイム", "着差", "単勝オッズ"],
        )
        馬.objects.bulk_update(
            更新対象馬_list,
            fields=[
                "通算平均距離",
                "基準曲線係数_序盤",
                "基準曲線係数_中盤",
                "基準曲線係数_終盤",
                "通算出走数",
            ],
        )

        対象レース_obj.状態 = レース.状態選択肢.終了
        対象レース_obj.save(update_fields=["状態"])

        return 結果_df
