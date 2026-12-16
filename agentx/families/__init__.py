"""Composition root: the ONLY place that registers capability families.

Adding a new capability = write a Family module and add it to
DEFAULT_FAMILY_CLASSES here. Nothing else changes — engine.py is locked.
"""
from agentx.core.contracts import FamilyRegistry
from agentx.families.graph import GraphFamily
from agentx.families.threads import ThreadsFamily
from agentx.families.formula_verification import FormulaFamily
from agentx.families.terminal import TerminalFamily
from agentx.families.git import GitFamily
from agentx.families.planning import PlanningFamily
from agentx.families.reporting import ReportingFamily
from agentx.families.reverse_engineering import ReverseEngineeringFamily
from agentx.families.search import SearchFamily
from agentx.families.learning import LearningFamily
from agentx.families.multilang import MultilangFamily
from agentx.families.repository import RepositoryFamily
from agentx.families.integrations import IntegrationsFamily
from agentx.families.data_analysis import DataAnalysisFamily
from agentx.families.code_review import CodeReviewFamily
from agentx.families.scheduling import ResourceSchedulingFamily
from agentx.families.log_analysis import LogAnalysisFamily
from agentx.families.text_metrics import TextMetricsFamily
from agentx.families.doc_compare import DocCompareFamily
from agentx.families.schema_copy import SchemaCopyFamily

DEFAULT_FAMILY_CLASSES = (
    GraphFamily,
    ThreadsFamily,
    FormulaFamily,
    TerminalFamily,
    GitFamily,
    PlanningFamily,
    ReportingFamily,
    ReverseEngineeringFamily,
    SearchFamily,
    LearningFamily,
    MultilangFamily,
    RepositoryFamily,
    IntegrationsFamily,
    DataAnalysisFamily,
    CodeReviewFamily,
    ResourceSchedulingFamily,
    LogAnalysisFamily,
    TextMetricsFamily,
    DocCompareFamily,
    SchemaCopyFamily,
)


def default_registry() -> FamilyRegistry:
    reg = FamilyRegistry()
    for cls in DEFAULT_FAMILY_CLASSES:
        reg.register(cls())
    return reg


def guarded_registry() -> "GuardedRegistry":
    """السجل الافتراضي كاملاً مغلّفاً بقاطع الدائرة الحتمي (v1.1.0):
    عزل العائلات المتعثرة بعد عتبة فشل متتالية، بلمس صفر للمحرك المقفل."""
    from agentx.core.resilience import GuardedRegistry
    return GuardedRegistry(default_registry())
