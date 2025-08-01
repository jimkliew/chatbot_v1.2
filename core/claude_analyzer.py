"""
Enterprise Claude Persona Analyzer
Uses Claude with temperature=0.1 for consistent, deterministic analysis
"""

import anthropic
import yaml
import json
import os
import time
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
import logging
from .config_manager import ConfigManager

logger = logging.getLogger(__name__)

@dataclass
class AnalysisResult:
    """Result of persona analysis"""
    success: bool
    config: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    processing_time: float = 0.0
    tokens_used: int = 0

class ClaudePersonaAnalyzer:
    """Enterprise-grade Claude analyzer with robust error handling and monitoring"""
    
    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager.get_config()
        self.client = self._initialize_client()
        self.analysis_cache = {}
        
    def _initialize_client(self) -> Optional[anthropic.Anthropic]:
        """Initialize Claude client with error handling"""
        api_key = os.getenv(self.config.api.anthropic_api_key_env)
        if not api_key:
            logger.error(f"API key not found in environment variable: {self.config.api.anthropic_api_key_env}")
            return None
        
        try:
            client = anthropic.Anthropic(api_key=api_key)
            # Test connection
            client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=10,
                messages=[{"role": "user", "content": "test"}]
            )
            logger.info("Claude client initialized successfully")
            return client
        except Exception as e:
            logger.error(f"Failed to initialize Claude client: {e}")
            return None
    
    def analyze_srt_file(self, srt_file_path: str, persona_id: str) -> AnalysisResult:
        """Analyze SRT file with comprehensive error handling and monitoring"""
        
        start_time = time.time()
        
        try:
            # Check cache first
            cache_key = f"{srt_file_path}_{persona_id}"
            if cache_key in self.analysis_cache:
                logger.info(f"Using cached analysis for {persona_id}")
                return self.analysis_cache[cache_key]
            
            # Validate inputs
            if not Path(srt_file_path).exists():
                return AnalysisResult(
                    success=False,
                    error=f"SRT file not found: {srt_file_path}",
                    processing_time=time.time() - start_time
                )
            
            # Parse SRT file
            from .srt_parser import SRTParser
            parser = SRTParser(srt_file_path)
            segments = parser.parse_srt()
            dialogue = parser.extract_dialogue_only()
            
            if not dialogue:
                return AnalysisResult(
                    success=False,
                    error=f"No dialogue found in SRT file: {srt_file_path}",
                    processing_time=time.time() - start_time
                )
            
            # Create analysis prompt
            analysis_prompt = self._create_enterprise_analysis_prompt(dialogue, persona_id)
            
            # Get Claude's analysis with retry logic
            response = self._call_claude_with_retry(analysis_prompt)
            
            if not response:
                return AnalysisResult(
                    success=False,
                    error="Failed to get response from Claude after retries",
                    processing_time=time.time() - start_time
                )
            
            # Parse Claude's response
            config = self._parse_claude_response(response, persona_id, srt_file_path)
            
            # Validate generated config
            if not self._validate_persona_config(config):
                return AnalysisResult(
                    success=False,
                    error="Generated config failed validation",
                    processing_time=time.time() - start_time
                )
            
            # Cache result
            result = AnalysisResult(
                success=True,
                config=config,
                processing_time=time.time() - start_time,
                tokens_used=response.usage.input_tokens + response.usage.output_tokens
            )
            
            self.analysis_cache[cache_key] = result
            logger.info(f"Successfully analyzed {persona_id} in {result.processing_time:.2f}s")
            
            return result
            
        except Exception as e:
            logger.error(f"Error analyzing {persona_id}: {e}")
            return AnalysisResult(
                success=False,
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    def _call_claude_with_retry(self, prompt: str) -> Optional[Any]:
        """Call Claude with retry logic and exponential backoff"""
        
        for attempt in range(self.config.api.retry_attempts):
            try:
                response = self.client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=self.config.api.max_tokens,
                    temperature=self.config.api.temperature,  # Set to 0.1 for consistency
                    timeout=self.config.api.timeout_seconds,
                    messages=[{
                        "role": "user",
                        "content": prompt
                    }]
                )
                return response
                
            except Exception as e:
                logger.warning(f"Claude call attempt {attempt + 1} failed: {e}")
                if attempt < self.config.api.retry_attempts - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff
                else:
                    logger.error(f"All Claude call attempts failed")
                    return None
    
    def _create_enterprise_analysis_prompt(self, dialogue: List[str], persona_id: str) -> str:
        """Create comprehensive analysis prompt for enterprise use"""
        
        # Combine dialogue into readable text (limit to first 100 segments for efficiency)
        full_text = " ".join(dialogue[:100])
        
        return f"""
You are an expert AI persona analyst specializing in creating detailed, accurate profiles for enterprise chatbot systems.

Analyze this interview transcript and create a comprehensive persona configuration. The person's dialogue is:

{full_text}

Based on this content, provide a detailed analysis in the following YAML format. Be precise, factual, and only include information explicitly mentioned in the transcript:

```yaml
name: "[Full Name - exact as mentioned]"
display_name: "[Display Name - can be shortened version]"
age: [Age if explicitly mentioned, otherwise null]
identity: "[Key identity descriptors based on what they say about themselves]"
srt_file: "data/{persona_id}.srt"
themes: 
  - "[Primary theme 1 - based on content analysis]"
  - "[Primary theme 2 - based on content analysis]"
  - "[Primary theme 3 - based on content analysis]"
  - "[Primary theme 4 - based on content analysis]"
communication_style: "[Describe their speaking style - formal/informal, pace, tone]"
key_topics:
  - "[Major topic 1 they discuss extensively]"
  - "[Major topic 2 they discuss extensively]"
  - "[Major topic 3 they discuss extensively]"
personality_traits:
  - "[Trait 1 - evidenced in their speech]"
  - "[Trait 2 - evidenced in their speech]"
  - "[Trait 3 - evidenced in their speech]"
life_experiences:
  - "[Key experience 1 - specific events mentioned]"
  - "[Key experience 2 - specific events mentioned]"
  - "[Key experience 3 - specific events mentioned]"
values_beliefs:
  - "[Value 1 - explicitly stated or strongly implied]"
  - "[Value 2 - explicitly stated or strongly implied]"
  - "[Value 3 - explicitly stated or strongly implied]"
sample_questions:
  - "[Question 1 that would naturally lead to meaningful conversation]"
  - "[Question 2 that would naturally lead to meaningful conversation]"
  - "[Question 3 that would naturally lead to meaningful conversation]"
background_summary: "[2-3 sentence factual summary of their background and key story]"
cultural_context: "[Cultural background and context if mentioned]"
professional_background: "[Work/career information if mentioned]"
family_context: "[Family information if mentioned]"
```

CRITICAL REQUIREMENTS:
1. Only include information that is EXPLICITLY mentioned in the transcript
2. Be factual and avoid assumptions
3. If information is not mentioned, use null or omit the field
4. Focus on creating a persona that can have authentic conversations
5. Ensure all themes and topics are directly supported by the content
6. Make sample questions specific to their actual experiences and topics

Quality standards:
- Accuracy: Only factual information from transcript
- Completeness: Include all relevant mentioned details
- Authenticity: Questions should relate to their actual experiences
- Consistency: All elements should work together for coherent persona
"""
    
    def _parse_claude_response(self, response: Any, persona_id: str, srt_file_path: str) -> Dict[str, Any]:
        """Parse Claude's response with robust error handling"""
        
        try:
            response_text = response.content[0].text
            
            # Extract YAML from Claude's response
            yaml_start = response_text.find("```yaml")
            yaml_end = response_text.find("```", yaml_start + 7)
            
            if yaml_start == -1 or yaml_end == -1:
                raise ValueError("Could not find YAML in Claude's response")
            
            yaml_content = response_text[yaml_start + 7:yaml_end].strip()
            
            # Parse YAML
            config = yaml.safe_load(yaml_content)
            
            # Add metadata
            config['persona_id'] = persona_id
            config['srt_file'] = srt_file_path
            config['created_by'] = 'claude_analyzer_enterprise'
            config['analysis_date'] = str(Path().cwd())
            config['model_used'] = 'claude-3-5-sonnet-20241022'
            config['temperature'] = self.config.api.temperature
            
            return config
            
        except Exception as e:
            logger.error(f"Error parsing Claude response: {e}")
            raise
    
    def _validate_persona_config(self, config: Dict[str, Any]) -> bool:
        """Validate generated persona configuration"""
        
        required_fields = ['name', 'display_name', 'themes', 'key_topics']
        
        for field in required_fields:
            if field not in config or not config[field]:
                logger.error(f"Missing required field: {field}")
                return False
        
        # Validate themes
        if not isinstance(config['themes'], list) or len(config['themes']) < 2:
            logger.error("Invalid themes format")
            return False
        
        # Validate key_topics
        if not isinstance(config['key_topics'], list) or len(config['key_topics']) < 2:
            logger.error("Invalid key_topics format")
            return False
        
        return True
    
    def batch_analyze(self, srt_files: Dict[str, str]) -> Dict[str, AnalysisResult]:
        """Analyze multiple SRT files in batch"""
        
        results = {}
        
        for persona_id, srt_path in srt_files.items():
            logger.info(f"Starting analysis of {persona_id}")
            result = self.analyze_srt_file(srt_path, persona_id)
            results[persona_id] = result
            
            if result.success:
                logger.info(f"✅ Successfully analyzed {persona_id}")
            else:
                logger.error(f"❌ Failed to analyze {persona_id}: {result.error}")
        
        return results 