"""
Universal SRT Parser for Interview Files
Generic parser that works with any interview SRT file
"""

import re
from typing import List, Dict, Any
from dataclasses import dataclass
import json

@dataclass
class SRTSegment:
    """Represents a single SRT subtitle segment"""
    index: int
    start_time: str
    end_time: str
    text: str
    duration_seconds: float
    
class SRTParser:
    """Universal parser for SRT subtitle files with content analysis capabilities"""
    
    def __init__(self, srt_file_path: str):
        self.srt_file_path = srt_file_path
        self.segments: List[SRTSegment] = []
        self.dialogue_only: List[str] = []
        self.content_summary = {}
        
    def parse_srt(self) -> List[SRTSegment]:
        """Parse SRT file into structured segments"""
        with open(self.srt_file_path, 'r', encoding='utf-8') as file:
            content = file.read()
        
        # Split by double newlines to get segments
        raw_segments = content.strip().split('\n\n')
        
        for raw_segment in raw_segments:
            lines = raw_segment.strip().split('\n')
            if len(lines) >= 3:
                # Parse segment index
                try:
                    index = int(lines[0].strip())
                except ValueError:
                    continue
                
                # Parse timestamp
                timestamp_match = re.match(r'(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})', lines[1])
                if timestamp_match:
                    start_time = timestamp_match.group(1)
                    end_time = timestamp_match.group(2)
                    
                    # Calculate duration
                    duration = self._calculate_duration(start_time, end_time)
                    
                    # Extract text (everything after timestamp line)
                    text = '\n'.join(lines[2:]).strip()
                    
                    segment = SRTSegment(
                        index=index,
                        start_time=start_time,
                        end_time=end_time,
                        text=text,
                        duration_seconds=duration
                    )
                    self.segments.append(segment)
        
        return self.segments
    
    def _calculate_duration(self, start_time: str, end_time: str) -> float:
        """Calculate duration in seconds between two timestamps"""
        def time_to_seconds(time_str):
            parts = time_str.split(':')
            hours = int(parts[0])
            minutes = int(parts[1])
            seconds_ms = parts[2].split(',')
            seconds = int(seconds_ms[0])
            milliseconds = int(seconds_ms[1])
            return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000
        
        return time_to_seconds(end_time) - time_to_seconds(start_time)
    
    def extract_dialogue_only(self) -> List[str]:
        """Extract only actual dialogue, filtering out music and sound effects"""
        dialogue_segments = []
        
        for segment in self.segments:
            text = segment.text.strip()
            
            # Skip music and sound effect descriptions
            if text.startswith('(') and text.endswith(')'):
                continue
            
            # Skip if it's just a description
            if 'music' in text.lower() or 'sighs' in text.lower():
                continue
                
            # Clean up the text
            cleaned_text = text.replace('\n', ' ').strip()
            if cleaned_text and len(cleaned_text) > 3:
                dialogue_segments.append(cleaned_text)
        
        self.dialogue_only = dialogue_segments
        return dialogue_segments
    
    def create_content_chunks(self) -> List[Dict[str, Any]]:
        """Create content chunks for vector database storage"""
        chunks = []
        
        # Individual segments
        for i, segment in enumerate(self.segments):
            if len(segment.text.strip()) > 20:  # Skip very short segments
                chunk = {
                    'id': f'segment_{i}',
                    'content': segment.text.strip(),
                    'timestamp': segment.start_time,
                    'duration': segment.duration_seconds,
                    'type': 'individual_segment'
                }
                chunks.append(chunk)
        
        # Thematic groups (3-5 related segments)
        current_group = []
        current_timestamps = []
        
        for i, segment in enumerate(self.segments):
            if len(segment.text.strip()) <= 20:
                continue
                
            current_group.append(segment.text.strip())
            current_timestamps.append(segment.start_time)
            
            # Create group when we have 3-5 segments or reach end
            if len(current_group) >= 5 or i == len(self.segments) - 1:
                if len(current_group) >= 2:  # Only create groups with 2+ segments
                    combined_content = ' '.join(current_group)
                    chunk = {
                        'id': f'theme_group_{len(chunks)}',
                        'content': combined_content,
                        'timestamp': current_timestamps[0],
                        'time_span': f"{current_timestamps[0]} - {current_timestamps[-1]}",
                        'segment_count': len(current_group),
                        'type': 'thematic_group'
                    }
                    chunks.append(chunk)
                
                current_group = []
                current_timestamps = []
        
        return chunks
    
    def _identify_theme(self, text: str) -> str:
        """Identify theme of text segment"""
        text_lower = text.lower()
        
        # Universal theme patterns
        theme_patterns = {
            'identity': ['name', 'age', 'born', 'raised', 'background', 'heritage'],
            'family': ['parents', 'family', 'mother', 'father', 'siblings', 'brother', 'sister'],
            'relationships': ['married', 'partner', 'spouse', 'dating', 'love', 'relationship'],
            'work_career': ['work', 'job', 'career', 'profession', 'business', 'occupation'],
            'education': ['school', 'education', 'learn', 'study', 'university', 'college'],
            'challenges': ['difficult', 'hard', 'struggle', 'pain', 'challenge', 'problem'],
            'values': ['believe', 'value', 'important', 'principle', 'faith', 'religion'],
            'social_issues': ['society', 'politics', 'social', 'community', 'rights', 'justice'],
            'wisdom': ['advice', 'learn', 'wisdom', 'message', 'young people', 'others'],
            'future': ['future', 'hope', 'goal', 'plan', 'want', 'dream', 'aspire'],
            'reflection': ['reflect', 'meaning', 'purpose', 'understand', 'realize'],
            'culture': ['culture', 'heritage', 'tradition', 'customs', 'language'],
            'health': ['health', 'medical', 'doctor', 'hospital', 'treatment'],
            'travel': ['travel', 'trip', 'visit', 'country', 'place', 'location'],
            'hobbies': ['hobby', 'interest', 'passion', 'enjoy', 'like', 'love doing']
        }
        
        # Score each theme
        theme_scores = {}
        for theme, patterns in theme_patterns.items():
            score = sum(1 for pattern in patterns if pattern in text_lower)
            if score > 0:
                theme_scores[theme] = score
        
        # Return highest scoring theme
        if theme_scores:
            return max(theme_scores, key=theme_scores.get)
        
        return 'general'
    
    def generate_person_summary(self) -> Dict[str, Any]:
        """Generate a summary of the person from their interview"""
        if not self.dialogue_only:
            self.extract_dialogue_only()
        
        # Combine all dialogue
        full_text = ' '.join(self.dialogue_only).lower()
        
        # Extract basic information
        summary = {
            'total_segments': len(self.segments),
            'dialogue_segments': len(self.dialogue_only),
            'total_duration': sum(seg.duration_seconds for seg in self.segments),
            'themes': self._extract_themes(full_text),
            'key_topics': self._extract_key_topics(full_text),
            'communication_style': self._analyze_communication_style(),
            'content_quality': self._assess_content_quality()
        }
        
        return summary
    
    def _extract_themes(self, full_text: str) -> List[str]:
        """Extract main themes from the interview"""
        theme_patterns = {
            'identity': ['name', 'age', 'born', 'raised', 'background', 'heritage'],
            'family': ['parents', 'family', 'mother', 'father', 'siblings'],
            'relationships': ['married', 'partner', 'spouse', 'dating', 'love'],
            'work_career': ['work', 'job', 'career', 'profession', 'business'],
            'education': ['school', 'education', 'learn', 'study', 'university'],
            'challenges': ['difficult', 'hard', 'struggle', 'pain', 'challenge'],
            'values': ['believe', 'value', 'important', 'principle', 'faith'],
            'social_issues': ['society', 'politics', 'social', 'community', 'rights'],
            'wisdom': ['advice', 'learn', 'wisdom', 'message', 'young people'],
            'future': ['future', 'hope', 'goal', 'plan', 'want', 'dream'],
            'reflection': ['reflect', 'meaning', 'purpose', 'understand', 'realize'],
            'culture': ['culture', 'heritage', 'tradition', 'customs', 'language'],
            'health': ['health', 'medical', 'doctor', 'hospital', 'treatment'],
            'travel': ['travel', 'trip', 'visit', 'country', 'place'],
            'hobbies': ['hobby', 'interest', 'passion', 'enjoy', 'like']
        }
        
        theme_scores = {}
        for theme, patterns in theme_patterns.items():
            score = sum(1 for pattern in patterns if pattern in full_text)
            if score > 0:
                theme_scores[theme] = score
        
        # Return top 5 themes
        sorted_themes = sorted(theme_scores.items(), key=lambda x: x[1], reverse=True)
        return [theme for theme, score in sorted_themes[:5]]
    
    def _extract_key_topics(self, full_text: str) -> List[str]:
        """Extract key topics discussed"""
        # This is a simplified version - in practice, you might use more sophisticated NLP
        topics = []
        
        # Look for common topic indicators
        topic_indicators = [
            'talk about', 'discuss', 'share', 'experience', 'story',
            'think about', 'feel about', 'opinion on', 'view on'
        ]
        
        for indicator in topic_indicators:
            if indicator in full_text:
                # Extract surrounding context
                start = max(0, full_text.find(indicator) - 50)
                end = min(len(full_text), full_text.find(indicator) + 100)
                context = full_text[start:end]
                topics.append(context.strip())
        
        return topics[:5]  # Return top 5 topics
    
    def _analyze_communication_style(self) -> Dict[str, Any]:
        """Analyze the person's communication style"""
        if not self.dialogue_only:
            return {}
        
        # Analyze sentence length
        sentence_lengths = [len(text.split()) for text in self.dialogue_only]
        avg_length = sum(sentence_lengths) / len(sentence_lengths) if sentence_lengths else 0
        
        # Analyze formality
        formal_words = ['therefore', 'however', 'furthermore', 'consequently', 'moreover']
        informal_words = ['yeah', 'um', 'uh', 'like', 'you know', 'sort of', 'kind of']
        
        formal_count = sum(1 for text in self.dialogue_only for word in formal_words if word in text.lower())
        informal_count = sum(1 for text in self.dialogue_only for word in informal_words if word in text.lower())
        
        # Determine style
        if formal_count > informal_count:
            style = "formal"
        elif informal_count > formal_count:
            style = "informal"
        else:
            style = "balanced"
        
        return {
            'style': style,
            'average_sentence_length': avg_length,
            'formality_score': formal_count / (formal_count + informal_count + 1)
        }
    
    def _assess_content_quality(self) -> Dict[str, Any]:
        """Assess the quality of the interview content"""
        if not self.dialogue_only:
            return {}
        
        total_words = sum(len(text.split()) for text in self.dialogue_only)
        unique_words = len(set(word.lower() for text in self.dialogue_only for word in text.split()))
        
        return {
            'total_words': total_words,
            'unique_words': unique_words,
            'vocabulary_diversity': unique_words / total_words if total_words > 0 else 0,
            'segment_count': len(self.dialogue_only),
            'average_segment_length': total_words / len(self.dialogue_only) if self.dialogue_only else 0
        }
    
    def export_for_vector_db(self, output_file: str = None) -> List[Dict[str, Any]]:
        """Export processed content for vector database storage"""
        chunks = self.create_content_chunks()
        
        # Add metadata
        for chunk in chunks:
            chunk['theme'] = self._identify_theme(chunk['content'])
            chunk['source_file'] = self.srt_file_path
        
        if output_file:
            with open(output_file, 'w') as f:
                json.dump(chunks, f, indent=2)
        
        return chunks 