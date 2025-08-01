"""
Enterprise Multi-Person Chatbot System
Core package for managing multiple AI personas
"""

__version__ = "2.0.0"
__author__ = "Enterprise Chatbot Team"

from .persona_manager import PersonaManager
from .universal_rag_system import UniversalRAGSystem
from .claude_analyzer import ClaudePersonaAnalyzer
from .config_manager import ConfigManager
from .monitoring import MonitoringManager

__all__ = [
    "PersonaManager",
    "UniversalRAGSystem", 
    "ClaudePersonaAnalyzer",
    "ConfigManager",
    "MonitoringManager"
] 