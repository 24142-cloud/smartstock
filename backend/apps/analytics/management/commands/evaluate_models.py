"""``python manage.py evaluate_models``: evaluate anomaly detection on the injected anomalies.

Run it on data seeded with ``seed_demo_data --months 18 --seed 42 --end-date 2026-12-24``
and ``--as-of 2026-12-24``: the same seed and date give the same data, ground truth and
report on any day. Writes, in the evaluation folder: ``anomalies.md`` (the report, in
French), ``anomalies_metrics.json`` (every number, for the full report of Phase 8) and
``img/anomalies_pr_curve.png``. The ground truth is read by this command only.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from apps.analytics.models import AnalyticsRun, RunModule
from apps.analytics.services import detection, evaluation
from apps.core import formatting as fr

DEFAULT_DIR = Path(settings.BASE_DIR).parent / "docs" / "evaluation"


class Command(BaseCommand):
    help = "Évalue la détection d'anomalies sur les anomalies injectées par seed_demo_data."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--as-of",
            type=date.fromisoformat,
            default=None,
            help="Dernier jour évalué AAAA-MM-JJ (défaut : aujourd'hui ; 2026-12-24 pour le "
            "rapport de référence).",
        )
        parser.add_argument(
            "--labels",
            type=Path,
            default=None,
            help="Vérité terrain (défaut : injected_anomalies.csv du dossier de sortie).",
        )
        parser.add_argument("--output", type=Path, default=DEFAULT_DIR, help="Dossier du rapport.")

    def handle(self, *args: Any, **options: Any) -> None:
        output: Path = options["output"]
        labels_path: Path = options["labels"] or output / "injected_anomalies.csv"
        if not labels_path.exists():
            raise CommandError(
                f"Vérité terrain introuvable : {labels_path}. Lancez d'abord seed_demo_data."
            )
        today = options["as_of"] or timezone.localdate()
        labels = evaluation.load_labels(labels_path)
        detector_settings = detection.detection_settings(AnalyticsRun(module=RunModule.ANOMALIES))
        self.stdout.write("Évaluation de la détection d'anomalies (mois par mois)…")
        scores = evaluation.score_history(today, detector_settings)
        result = evaluation.evaluate(scores, labels, detector_settings)
        result["as_of"] = today.isoformat()

        (output / "img").mkdir(parents=True, exist_ok=True)
        (output / "anomalies_metrics.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        plot_curves(result, output / "img" / "anomalies_pr_curve.png")
        (output / "anomalies.md").write_text(report(result), encoding="utf-8")
        for method in evaluation.METHODS:
            block = result["methods"][method]
            default = block["default"]
            self.stdout.write(
                f"  {block['label']} : précision {fr.percent(default['precision'])}, rappel "
                f"{fr.percent(default['recall'])}, F1 {fr.number(default['f1'], 3)}"
            )
        self.stdout.write(self.style.SUCCESS(f"Rapport écrit dans {output}."))


COLORS = {"rules": "#8f8dd6", "ml": "#6f9e0a", "ensemble": "#2b2140"}


def plot_curves(result: dict[str, Any], path: Path) -> None:
    """The three precision-recall curves, each with its best-F1 point."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(7.5, 5), dpi=150)
    for method in evaluation.METHODS:
        block = result["methods"][method]
        curve = block["curve"]
        axis.plot(
            curve["recall"],
            curve["precision"],
            color=COLORS[method],
            linewidth=2,
            label=f"{block['label']} (PR moyenne {fr.number(block['average_precision'], 2)})",
        )
        best = block["best"]
        axis.scatter([best["recall"]], [best["precision"]], color=COLORS[method], s=40, zorder=3)
    axis.set_xlabel("Rappel")
    axis.set_ylabel("Précision")
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1.02)
    axis.grid(axis="y", color="#e6e5fa")
    axis.spines[["top", "right"]].set_visible(False)
    axis.set_title("Courbes précision-rappel (point = seuil au meilleur F1)", fontsize=11)
    axis.legend(frameon=False, fontsize=9, loc="lower left")
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)


KIND_LABELS = {
    "LARGE_OUT": "Sortie anormalement élevée",
    "BURST": "Rafale de mouvements",
    "SUDDEN_VARIATION": "Variation soudaine",
    "LARGE_ADJUSTMENT": "Ajustement important",
    "FREQUENT_ADJUSTMENTS": "Ajustements répétés",
    "LOSS_SPIKE": "Pic de pertes",
    "OFF_HOURS": "Hors jours ou heures ouvrés",
}


def _pct(value: float) -> str:
    return fr.percent(value).replace(fr.NBSP, " ")


def report(result: dict[str, Any]) -> str:
    """The report in Markdown (French)."""
    methods = result["methods"]
    lines = [
        "# Évaluation de la détection d'anomalies",
        "",
        f"Données : `seed_demo_data --months 18 --seed 42 --end-date {result['as_of']}` ; "
        f"{fr.number(result['movements']).replace(fr.NBSP, ' ')} mouvements évalués, dont "
        f"{fr.number(result['anomalies']).replace(fr.NBSP, ' ')} mouvements d'anomalies injectées "
        "(vérité terrain `injected_anomalies.csv`, lue uniquement par `evaluate_models`).",
        "",
        "Méthode : l'historique est noté comme le fait une première exécution — mois par mois, "
        "chaque mois avec des détecteurs ajustés sur les 12 mois saisis avant lui (aucun "
        "détecteur ne voit les mouvements qu'il juge). Les 30 premiers jours servent "
        "d'historique et ne sont pas notés. Un mouvement est compté détecté quand son score "
        "atteint le seuil.",
        "",
        "## Résultats au seuil de l'application",
        "",
        "| Méthode | Seuil | Signalés | Précision | Rappel | F1 | PR moyenne |",
        "|---|---|--:|--:|--:|--:|--:|",
    ]
    seuils = {
        "rules": "une règle se déclenche",
        "ml": "score ≥ 0,50",
        "ensemble": "score ≥ seuil moyen",
    }
    for method in evaluation.METHODS:
        block = methods[method]
        default = block["default"]
        lines.append(
            f"| {block['label']} | {seuils[method]} | {default['flagged']} | "
            f"{_pct(default['precision'])} | {_pct(default['recall'])} | "
            f"{fr.number(default['f1'], 3)} | {fr.number(block['average_precision'], 3)} |"
        )
    lines += [
        "",
        "## Meilleur seuil (F1 maximal sur la courbe précision-rappel)",
        "",
        "| Méthode | Seuil | Précision | Rappel | F1 |",
        "|---|--:|--:|--:|--:|",
    ]
    for method in evaluation.METHODS:
        block = methods[method]
        best = block["best"]
        lines.append(
            f"| {block['label']} | {fr.number(best['threshold'], 3)} | {_pct(best['precision'])} | "
            f"{_pct(best['recall'])} | {fr.number(best['f1'], 3)} |"
        )
    lines += [
        "",
        "Le meilleur seuil est calculé avec la vérité terrain : c'est une borne de ce que la "
        "méthode peut atteindre, pas un réglage appliqué automatiquement. Les seuils de "
        "l'application restent ceux des paramètres du système.",
        "",
        "![Courbes précision-rappel](img/anomalies_pr_curve.png)",
        "",
        "## Rappel par type d'anomalie injectée (seuil de l'application)",
        "",
        "| Type | Règles | ML | Ensemble |",
        "|---|--:|--:|--:|",
    ]
    for kind, label in KIND_LABELS.items():
        values = [methods[m]["recall_by_kind"].get(kind) for m in evaluation.METHODS]
        if all(value is None for value in values):
            continue
        cells = " | ".join("—" if v is None else _pct(v) for v in values)
        lines.append(f"| {label} | {cells} |")
    lines += [
        "",
        "## Lecture des résultats",
        "",
        "- Les règles trouvent presque toutes les anomalies injectées : chacune décrit un "
        "comportement précis (rafale, heure, ajustement, quantité) et l'explique en une phrase.",
        "- Le ML seul est faible : ses variables décrivent un mouvement isolé, alors que la "
        "plupart des anomalies injectées (rafales, journées chargées, saisies de nuit) ne se "
        "voient qu'en contexte ou ressemblent, une à une, à des mouvements normaux. Il repère "
        "surtout les pertes et les ajustements inhabituels.",
        "- L'ensemble garde le rappel des règles et classe mieux les signalements : à rappel "
        "égal, ses scores mettent les vraies anomalies devant (PR moyenne plus élevée), ce "
        "qui rend le niveau de risque utile pour trier les vérifications.",
        "- Les faux positifs restants viennent surtout des journées de forte demande de "
        "produits à demande irrégulière et de grosses sorties réelles : ce sont les cas que "
        "la vérification (« Justifiée », « Fausse alerte ») sert à écarter, et qui sortent "
        "ensuite de l'entraînement.",
        "- Les conditions « au moins 3 fois la sortie habituelle » (sortie élevée) et « au-dessus "
        "du jour le plus chargé des 12 mois précédents » (variation soudaine) ont été ajoutées "
        "après une première évaluation (précision des règles 22 %) : elles sont explicables "
        "pour l'utilisateur, mais ont été choisies en regardant ces données ; les chiffres "
        "ci-dessus sont donc optimistes pour une autre entreprise.",
        "",
    ]
    return "\n".join(lines)
