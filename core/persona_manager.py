"""
Enterprise Persona Manager
Manages multiple AI personas with enterprise-grade features
"""

import json
import pickle
import yaml
import os
import time
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, asdict
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

from .config_manager import ConfigManager
from .claude_analyzer import ClaudePersonaAnalyzer
from .universal_rag_system import UniversalRAGSystem
from .monitoring import MonitoringManager

logger = logging.getLogger(__name__)

@dataclass
class PersonaMetadata:
    """Metadata for a persona"""
    persona_id: str
    name: str
    display_name: str
    created_date: str
    last_updated: str
    status: str  # 'active', 'processing', 'error', 'disabled'
    chunk_count: int
    embedding_size: int
    total_tokens: int
    processing_time: float

class PersonaManager:
    """Enterprise persona manager with concurrent processing and monitoring"""
    
    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager.get_config()
        self.monitoring = MonitoringManager(config_manager)
        self.claude_analyzer = ClaudePersonaAnalyzer(config_manager)
        self.personas: Dict[str, UniversalRAGSystem] = {}
        self.metadata: Dict[str, PersonaMetadata] = {}
        self.lock = threading.Lock()
        
        # Load existing personas
        self._load_existing_personas()
        
        logger.info(f"PersonaManager initialized with {len(self.personas)} personas")
    
    def _load_existing_personas(self):
        """Load existing personas from storage"""
        personas_dir = Path(self.config.storage.personas_dir)
        
        if not personas_dir.exists():
            return
        
        for persona_dir in personas_dir.iterdir():
            if persona_dir.is_dir():
                persona_id = persona_dir.name
                config_file = persona_dir / "config.json"
                
                if config_file.exists():
                    try:
                        with open(config_file, 'r') as f:
                            config = json.load(f)
                        
                        # Load RAG system
                        rag_system = UniversalRAGSystem(persona_id, config)
                        rag_system.load_from_directory(persona_dir)
                        
                        self.personas[persona_id] = rag_system
                        
                        # Load metadata
                        metadata_file = persona_dir / "metadata.json"
                        if metadata_file.exists():
                            with open(metadata_file, 'r') as f:
                                metadata_data = json.load(f)
                                self.metadata[persona_id] = PersonaMetadata(**metadata_data)
                        
                        logger.info(f"Loaded existing persona: {persona_id}")
                        
                    except Exception as e:
                        logger.error(f"Error loading persona {persona_id}: {e}")
    
    def add_persona(self, srt_file_path: str, persona_id: str) -> bool:
        """Add new persona with comprehensive processing"""
        
        start_time = time.time()
        
        try:
            with self.lock:
                # Update status
                self._update_persona_status(persona_id, "processing")
                
                # Analyze with Claude
                logger.info(f"Analyzing {persona_id} with Claude...")
                analysis_result = self.claude_analyzer.analyze_srt_file(srt_file_path, persona_id)
                
                if not analysis_result.success:
                    self._update_persona_status(persona_id, "error", analysis_result.error)
                    return False
                
                # Create RAG system
                logger.info(f"Creating RAG system for {persona_id}...")
                rag_system = UniversalRAGSystem(persona_id, analysis_result.config)
                
                # Process SRT file
                rag_system.process_srt_file(srt_file_path)
                rag_system.create_embeddings()
                rag_system.build_faiss_index()
                
                # Save to storage
                persona_dir = Path(self.config.storage.personas_dir) / persona_id
                persona_dir.mkdir(parents=True, exist_ok=True)
                
                rag_system.save_to_directory(persona_dir)
                
                # Save config
                with open(persona_dir / "config.json", 'w') as f:
                    json.dump(analysis_result.config, f, indent=2)
                
                # Create metadata
                metadata = PersonaMetadata(
                    persona_id=persona_id,
                    name=analysis_result.config['name'],
                    display_name=analysis_result.config['display_name'],
                    created_date=time.strftime("%Y-%m-%d %H:%M:%S"),
                    last_updated=time.strftime("%Y-%m-%d %H:%M:%S"),
                    status="active",
                    chunk_count=len(rag_system.chunks),
                    embedding_size=rag_system.get_embedding_size(),
                    total_tokens=analysis_result.tokens_used,
                    processing_time=time.time() - start_time
                )
                
                # Save metadata
                with open(persona_dir / "metadata.json", 'w') as f:
                    json.dump(asdict(metadata), f, indent=2)
                
                # Add to memory
                self.personas[persona_id] = rag_system
                self.metadata[persona_id] = metadata
                
                # Update monitoring
                self.monitoring.record_persona_created(persona_id, metadata)
                
                logger.info(f"✅ Successfully created persona {persona_id} in {metadata.processing_time:.2f}s")
                return True
                
        except Exception as e:
            logger.error(f"Error creating persona {persona_id}: {e}")
            self._update_persona_status(persona_id, "error", str(e))
            return False
    
    def batch_add_personas(self, srt_files: Dict[str, str], max_workers: int = 4) -> Dict[str, bool]:
        """Add multiple personas concurrently"""
        
        results = {}
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_persona = {
                executor.submit(self.add_persona, srt_path, persona_id): persona_id
                for persona_id, srt_path in srt_files.items()
            }
            
            for future in as_completed(future_to_persona):
                persona_id = future_to_persona[future]
                try:
                    success = future.result()
                    results[persona_id] = success
                except Exception as e:
                    logger.error(f"Error in batch processing {persona_id}: {e}")
                    results[persona_id] = False
        
        return results
    
    def get_persona(self, persona_id: str) -> Optional[UniversalRAGSystem]:
        """Get specific persona"""
        return self.personas.get(persona_id)
    
    def list_personas(self) -> List[Dict[str, Any]]:
        """List all personas with metadata"""
        personas_list = []
        
        for persona_id, metadata in self.metadata.items():
            persona_info = {
                'id': persona_id,
                'name': metadata.name,
                'display_name': metadata.display_name,
                'status': metadata.status,
                'chunk_count': metadata.chunk_count,
                'created_date': metadata.created_date,
                'last_updated': metadata.last_updated
            }
            personas_list.append(persona_info)
        
        return sorted(personas_list, key=lambda x: x['name'])
    
    def update_persona(self, persona_id: str) -> bool:
        """Update existing persona"""
        if persona_id not in self.personas:
            logger.error(f"Persona {persona_id} not found")
            return False
        
        # Get original SRT file path
        config = self.personas[persona_id].config
        srt_file_path = config.get('srt_file')
        
        if not srt_file_path or not Path(srt_file_path).exists():
            logger.error(f"SRT file not found for {persona_id}")
            return False
        
        # Remove old persona
        self.delete_persona(persona_id)
        
        # Recreate persona
        return self.add_persona(srt_file_path, persona_id)
    
    def delete_persona(self, persona_id: str) -> bool:
        """Delete persona"""
        try:
            # Remove from memory
            if persona_id in self.personas:
                del self.personas[persona_id]
            
            if persona_id in self.metadata:
                del self.metadata[persona_id]
            
            # Remove from storage
            persona_dir = Path(self.config.storage.personas_dir) / persona_id
            if persona_dir.exists():
                import shutil
                shutil.rmtree(persona_dir)
            
            logger.info(f"Deleted persona: {persona_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting persona {persona_id}: {e}")
            return False
    
    def get_persona_stats(self) -> Dict[str, Any]:
        """Get comprehensive statistics about all personas"""
        stats = {
            'total_personas': len(self.personas),
            'active_personas': sum(1 for m in self.metadata.values() if m.status == 'active'),
            'total_chunks': sum(m.chunk_count for m in self.metadata.values()),
            'total_embeddings_size': sum(m.embedding_size for m in self.metadata.values()),
            'total_tokens_used': sum(m.total_tokens for m in self.metadata.values()),
            'average_processing_time': sum(m.processing_time for m in self.metadata.values()) / len(self.metadata) if self.metadata else 0
        }
        
        return stats
    
    def _update_persona_status(self, persona_id: str, status: str, error: str = None):
        """Update persona status"""
        if persona_id in self.metadata:
            self.metadata[persona_id].status = status
            self.metadata[persona_id].last_updated = time.strftime("%Y-%m-%d %H:%M:%S")
        
        # Save to file
        persona_dir = Path(self.config.storage.personas_dir) / persona_id
        if persona_dir.exists():
            metadata_file = persona_dir / "metadata.json"
            if metadata_file.exists():
                with open(metadata_file, 'r') as f:
                    metadata_data = json.load(f)
                
                metadata_data['status'] = status
                metadata_data['last_updated'] = time.strftime("%Y-%m-%d %H:%M:%S")
                if error:
                    metadata_data['error'] = error
                
                with open(metadata_file, 'w') as f:
                    json.dump(metadata_data, f, indent=2) 