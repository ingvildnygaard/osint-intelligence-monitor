"""AI intelligence analysis layer."""

from osint_monitor.intelligence.ai_provider import (
    AIError,
    AIProvider,
    AIResponse,
    AISchemaError,
    AIUnavailable,
    build_ai_provider,
    parse_structured,
)
from osint_monitor.intelligence.classifier import ClassificationResult, Classifier
from osint_monitor.intelligence.confidence_assessment import (
    ConfidenceAssessment,
    ConfidenceAssessor,
)
from osint_monitor.intelligence.entity_extractor import EntityAnalysis, EntityExtractor
from osint_monitor.intelligence.event_clustering import ArticleCluster, cluster_articles
from osint_monitor.intelligence.event_detector import (
    DetectedEvent,
    EventDetector,
    detect_from_articles,
)
from osint_monitor.intelligence.implications import ImplicationAssessment, ImplicationEngine
from osint_monitor.intelligence.ollama_provider import OllamaProvider
from osint_monitor.intelligence.pipeline import IntelligencePipeline, PipelineStats, run_pipeline
from osint_monitor.intelligence.schemas import (
    ClassificationOutput,
    ConfidenceOutput,
    EntityOutput,
    EventOutput,
    ImplicationOutput,
    SummaryOutput,
    TrendOutput,
)
from osint_monitor.intelligence.summarizer import AnalysisResult, Summarizer
from osint_monitor.intelligence.trend_analysis import TrendAnalyzer, TrendReport

__all__ = [
    "AIError",
    "AIProvider",
    "AIResponse",
    "AISchemaError",
    "AIUnavailable",
    "AnalysisResult",
    "ArticleCluster",
    "ClassificationOutput",
    "ClassificationResult",
    "Classifier",
    "ConfidenceAssessment",
    "ConfidenceAssessor",
    "ConfidenceOutput",
    "DetectedEvent",
    "EntityAnalysis",
    "EntityExtractor",
    "EntityOutput",
    "EventDetector",
    "EventOutput",
    "ImplicationAssessment",
    "ImplicationEngine",
    "ImplicationOutput",
    "IntelligencePipeline",
    "OllamaProvider",
    "PipelineStats",
    "Summarizer",
    "SummaryOutput",
    "TrendAnalyzer",
    "TrendOutput",
    "TrendReport",
    "build_ai_provider",
    "cluster_articles",
    "detect_from_articles",
    "parse_structured",
    "run_pipeline",
]
