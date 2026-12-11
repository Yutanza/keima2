import numpy as np
import pandas as pd


# ==========================================
# 1. カテゴリ変換辞書・定数規格
# ==========================================
種別変換_dict: dict[str, int] = {"ダ": 0, "ダート": 0, "芝": 1}
性別変換_dict: dict[str, int] = {"牡": 0, "牝": 1, "セ": 0}
方向変換_dict: dict[str, int] = {"右": 0, "左": 1, "直線": 2}
天気変換_dict: dict[str, int] = {"晴": 0, "曇": 1, "小雨": 2, "雨": 3, "小雪": 4, "雪": 5}
馬場変換_dict: dict[str, int] = {"良": 0, "稍": 1, "稍重": 1, "重": 2, "不": 3, "不良": 3}

# 偏差重量曲線 [0, 1] を評価する3つの基準進行度（序盤・中盤・終盤）
曲線評価点_tuple: tuple[float, float, float] = (0.2, 0.5, 0.9)


def convert_区分コード(値_str: str, 変換辞書_dict: dict[str, int], 既定値_int: int = 0) -> int:
    """文字列マスタを学習器入力用の整数コードへ安全に変換する"""
    if not 値_str:
        return 既定値_int
    return 変換辞書_dict.get(値_str.strip(), 既定値_int)


# ==========================================
# 2. 脚質および曲線評価の純粋算式
# ==========================================
def 判定_脚質(区間着順_list: list[int], 総頭数_N: int) -> int:
    """道中区間の平均順位から走破位置取りを判定する（0:逃げ, 1:先行, 2:差し, 3:追込）"""
    道中順位_list = 区間着順_list[:-1] if len(区間着順_list) >= 2 else 区間着順_list
    平均順位_float = sum(道中順位_list) / len(道中順位_list)

    if 平均順位_float <= 総頭数_N / 4:
        return 0
    elif 平均順位_float <= (2 * 総頭数_N) / 4:
        return 1
    elif 平均順位_float <= (3 * 総頭数_N) / 4:
        return 2
    return 3


def 判定_曲線脚質(
    序盤係数_float: float, 中盤係数_float: float, 終盤係数_float: float
) -> int:
    """馬固有の偏差重量曲線係数から固有脚質を判定する（0:逃げ, 1:先行, 2:差し, 3:追込）"""
    道中位置指標_float = 0.6 * 序盤係数_float + 0.4 * 中盤係数_float

    if 序盤係数_float >= 1.15 and 道中位置指標_float >= 1.14:
        return 0
    elif 道中位置指標_float >= 1.04:
        return 1
    elif 道中位置指標_float >= 0.90:
        return 2
    return 3


def calc_単走曲線評価値(
    進行度_list: list[float], 偏差重量_list: list[float]
) -> tuple[float, float, float]:
    """1レース分の区間進行度と結果偏差重量から基準評価点上の曲線値を線形補間する"""
    if not 進行度_list or not 偏差重量_list:
        return (1.0, 1.0, 1.0)

    x_array = np.array([0.0] + 進行度_list, dtype=float)
    y_array = np.array([1.0] + 偏差重量_list, dtype=float)
    評価値_array = np.interp(曲線評価点_tuple, x_array, y_array)
    return (
        round(float(評価値_array[0]), 4),
        round(float(評価値_array[1]), 4),
        round(float(評価値_array[2]), 4),
    )


# ==========================================
# 3. レース統計・正規化・着差変換計算機
# ==========================================
class レース統計計算機:
    """純粋な数理計算だけを切り出した計算クラス"""

    @staticmethod
    def calc_偏差重量(各レース_sr: pd.Series, 下限値_float: float = 1.0) -> pd.Series:
        出走数_N = len(各レース_sr)
        標準偏差_float = 各レース_sr.std(ddof=0)
        if 標準偏差_float == 0:
            偏差値_sr = pd.Series([50.0] * 出走数_N, index=各レース_sr.index)
        else:
            偏差値_sr = 50.0 + 10.0 * (各レース_sr - 各レース_sr.mean()) / 標準偏差_float
        偏差値_sr = 偏差値_sr.clip(lower=下限値_float)
        return (偏差値_sr / 偏差値_sr.sum()) * 出走数_N

    @staticmethod
    def calc_逆偏差重量(偏差重量: pd.Series | np.ndarray) -> pd.Series | np.ndarray:
        """平均1.0の偏差重量を平均50.0の偏差値尺度へ復元する"""
        return 偏差重量 * 50.0

    @staticmethod
    def calc_正規化(各レース_sr: pd.Series) -> pd.Series:
        出走数_N = len(各レース_sr)
        合計値_float = 各レース_sr.sum()
        if 合計値_float == 0:
            return pd.Series([1.0] * 出走数_N, index=各レース_sr.index)
        return 各レース_sr / 合計値_float * 出走数_N

    @staticmethod
    def calc_着差表記(タイム差_float: float) -> str:
        """走破タイム差を競馬の着差表記へ変換する"""
        if タイム差_float <= 0.0:
            return ""
        elif タイム差_float <= 0.02:
            return "ハナ"
        elif タイム差_float <= 0.05:
            return "アタマ"
        elif タイム差_float <= 0.10:
            return "クビ"

        馬身_float = タイム差_float / 0.16
        if 馬身_float >= 10.0:
            return "大差"

        整数部_int = int(馬身_float)
        端数_float = 馬身_float - 整数部_int
        if 端数_float < 0.125:
            分数_str = ""
        elif 端数_float < 0.375:
            分数_str = "1/4"
        elif 端数_float < 0.625:
            分数_str = "1/2"
        elif 端数_float < 0.875:
            分数_str = "3/4"
        else:
            整数部_int += 1
            分数_str = ""

        return f"{整数部_int} {分数_str}".strip() if 整数部_int > 0 else 分数_str
