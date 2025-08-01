"""
Enterprise Configuration Management
Handles all system configuration with validation and hot-reloading
"""

import os
import yaml
import json
from pathlib import Path
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field, validator
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

class SystemConfig(BaseModel):
    """System-wide configuration"""
    embedding_model: str = Field(default="all-MiniLM-L6-v2", description="Embedding model to use")
    max_context_length: int = Field(default=1200, ge=100, le=2000)
    top_k_results: int = Field(default=5, ge=1, le=20)
    chunk_size: int = Field(default=200, ge=50, le=500)
    overlap_size: int = Field(default=50, ge=0, le=100)
    
    class Config:
        extra = "forbid"

class StorageConfig(BaseModel):
    """Storage configuration"""
    personas_dir: str = Field(default="personas")
    cache_dir: str = Field(default="cache")
    logs_dir: str = Field(default="logs")
    temp_dir: str = Field(default="temp")
    
    class Config:
        extra = "forbid"

class APIConfig(BaseModel):
    """API configuration"""
    anthropic_api_key_env: str = Field(default="ANTHROPIC_API_KEY")
    max_tokens: int = Field(default=1000, ge=100, le=4000)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)  # Set to 0.1 for consistency
    timeout_seconds: int = Field(default=30, ge=5, le=120)
    retry_attempts: int = Field(default=3, ge=1, le=5)
    
    class Config:
        extra = "forbid"

class MonitoringConfig(BaseModel):
    """Monitoring configuration"""
    enable_prometheus: bool = Field(default=True)
    enable_sentry: bool = Field(default=True)
    log_level: str = Field(default="INFO")
    metrics_port: int = Field(default=9090)
    
    class Config:
        extra = "forbid"

class EnterpriseConfig(BaseModel):
    """Complete enterprise configuration"""
    system: SystemConfig = Field(default_factory=SystemConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    monitoring: MonitoringConfig = Field(default_factory=MonitoringConfig)
    
    class Config:
        extra = "forbid"

class ConfigManager:
    """Enterprise configuration manager with validation and hot-reloading"""
    
    def __init__(self, config_path: str = "config/system_config.yaml"):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self._setup_directories()
        logger.info(f"Configuration loaded from {config_path}")
    
    def _load_config(self) -> EnterpriseConfig:
        """Load and validate configuration"""
        if not self.config_path.exists():
            logger.warning(f"Config file {self.config_path} not found, using defaults")
            return EnterpriseConfig()
        
        try:
            with open(self.config_path, 'r') as f:
                config_data = yaml.safe_load(f)
            
            return EnterpriseConfig(**config_data)
        except Exception as e:
            logger.error(f"Error loading config: {e}")
            return EnterpriseConfig()
    
    def _setup_directories(self):
        """Create necessary directories"""
        dirs = [
            self.config.storage.personas_dir,
            self.config.storage.cache_dir,
            self.config.storage.logs_dir,
            self.config.storage.temp_dir
        ]
        
        for dir_path in dirs:
            Path(dir_path).mkdir(parents=True, exist_ok=True)
    
    def reload_config(self) -> bool:
        """Hot-reload configuration"""
        try:
            self.config = self._load_config()
            logger.info("Configuration reloaded successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to reload config: {e}")
            return False
    
    def get_config(self) -> EnterpriseConfig:
        """Get current configuration"""
        return self.config
    
    def update_config(self, updates: Dict[str, Any]) -> bool:
        """Update configuration and save to file"""
        try:
            # Update config
            current_data = self.config.dict()
            current_data.update(updates)
            
            # Validate new config
            new_config = EnterpriseConfig(**current_data)
            
            # Save to file
            with open(self.config_path, 'w') as f:
                yaml.dump(current_data, f, default_flow_style=False, indent=2)
            
            self.config = new_config
            logger.info("Configuration updated and saved")
            return True
            
        except Exception as e:
            logger.error(f"Failed to update config: {e}")
            return False 