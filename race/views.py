from django.shortcuts import render

# Create your views here.
from django.shortcuts import get_object_or_404, redirect, render

from race.forms import レース開催Form
from race.models import レース, レースTb,馬
from race.syussou_junbi.syussou_sakusei import レース出走作成


def race_list_create(request):
    """レース開催フォームの表示・実行、および開催済みレース一覧"""
    if request.method == "POST":
        form = レース開催Form(request.POST)
        if form.is_valid():
            race = レース出走作成(**form.cleaned_data)
            return redirect("race:result", race_id=race.レースID)
    else:
        form = レース開催Form()

    races = レース.objects.order_by("-レースID")
    return render(
        request,
        "race/race_list.html",
        {
            "form": form,
            "races": races,
        },
    )


def race_result(request, race_id: str):
    """予測・再現実行後の確定出走表（結果）表示"""
    race = get_object_or_404(レース, レースID=race_id)
    entries = (
        レースTb.objects.filter(レース=race)
        .select_related("馬")
        .order_by("予想着順", "馬番")
    )
    return render(
        request,
        "race/result.html",
        {
            "race": race,
            "entries": entries,
        },
    )


#==============
#馬の詳細表示用


def _to_star_gauge(val: float) -> str:
    """0.0〜1.0の技能値を10段階の星ゲージ文字列へ変換する"""
    stars = max(1, min(10, round(val * 10)))
    return "★" * stars + "☆" * (10 - stars)


def _calc_running_style_index(early_coef: float, late_coef: float) -> tuple[float, int]:
    """序盤・終盤の曲線係数から脚質指標値と4段階ゲージ位置（0〜3）を返す"""
    index_val = round(-1.0 * (early_coef ** 2) + 1.0 * (late_coef ** 2), 3)
    if index_val < -0.5:
        pos = 0
    elif index_val < 0.0:
        pos = 1
    elif index_val < 0.5:
        pos = 2
    else:
        pos = 3
    return index_val, pos


# （既存の race_list_create, race_result はそのまま）


def horse_detail(request, horse_id: str):
    """競走馬の能力指標と過去出走成績の表示"""
    horse = get_object_or_404(馬, 馬_id=horse_id)
    histories = (
        horse.出走履歴一覧.select_related("レース")
        .order_by("-レース__レースID")
    )

    style_val, style_pos = _calc_running_style_index(
        horse.出走前曲線係数_序盤,
        horse.出走前曲線係数_終盤,
    )

    return render(
        request,
        "race/horse_detail.html",
        {
            "horse": horse,
            "histories": histories,
            "speed_stars": _to_star_gauge(horse.スピード),
            "stamina_stars": _to_star_gauge(horse.持久力),
            "guts_stars": _to_star_gauge(horse.勝負根性),
            "style_val": style_val,
            "style_pos": style_pos,
            "style_slots": range(4),
        },
    )
