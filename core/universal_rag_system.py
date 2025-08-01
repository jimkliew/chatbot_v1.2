"""
Universal RAG (Retrieval-Augmented Generation) System
Generic RAG system that works for any persona with FAISS vector database
"""

import numpy as np
import json
import re
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import pickle
from pathlib import Path

# Vector database and embeddings
try:
    import faiss
    from sentence_transformers import SentenceTransformer
    FAISS_AVAILABLE = True
except ImportError:
    print("FAISS and sentence-transformers not available. Install with:")
    print("pip install faiss-cpu sentence-transformers")
    FAISS_AVAILABLE = False

from .srt_parser import SRTParser

@dataclass
class DocumentChunk:
    """Represents a chunk of interview content"""
    id: str
    content: str
    theme: str
    timestamp: str
    metadata: Dict[str, Any]
    embedding: Optional[np.ndarray] = None

class UniversalRAGSystem:
    """
    Universal Retrieval-Augmented Generation system for any persona
    Uses FAISS for fast semantic similarity search
    """
    
    def __init__(self, persona_id: str, persona_config: Dict[str, Any], model_name: str = "all-MiniLM-L6-v2"):
        self.persona_id = persona_id
        self.persona_config = persona_config
        self.model_name = model_name
        self.chunks: List[DocumentChunk] = []
        self.faiss_index = None
        self.embeddings_model = None
        
        if FAISS_AVAILABLE:
            self.embeddings_model = SentenceTransformer(model_name)
        
        # Extract persona context for prompt engineering
        self.persona_context = self._extract_persona_context()
    
    def _extract_persona_context(self) -> Dict[str, Any]:
        """Extract persona context from configuration"""
        return {
            'name': self.persona_config.get('name', 'Unknown'),
            'age': self.persona_config.get('age'),
            'identity': self.persona_config.get('identity', 'Interview participant'),
            'key_traits': self.persona_config.get('personality_traits', []),
            'communication_style': self.persona_config.get('communication_style', 'Conversational'),
            'themes': self.persona_config.get('themes', []),
            'key_topics': self.persona_config.get('key_topics', []),
            'values_beliefs': self.persona_config.get('values_beliefs', []),
            'life_experiences': self.persona_config.get('life_experiences', [])
        }
    
    def process_srt_file(self, srt_file_path: str) -> List[DocumentChunk]:
        """Process the entire SRT file and create semantic chunks"""
        
        # Parse SRT file
        parser = SRTParser(srt_file_path)
        segments = parser.parse_srt()
        dialogue_segments = parser.extract_dialogue_only()
        
        print(f"📖 Processing {len(segments)} total segments")
        print(f"💬 Extracted {len(dialogue_segments)} dialogue segments")
        
        # Create chunks with different granularities
        chunks = []
        
        # Method 1: Individual dialogue segments
        for i, dialogue in enumerate(dialogue_segments):
            if len(dialogue.strip()) > 20:  # Skip very short segments
                chunk = DocumentChunk(
                    id=f"segment_{i}",
                    content=dialogue.strip(),
                    theme=self._classify_theme(dialogue),
                    timestamp=segments[i].start_time if i < len(segments) else "unknown",
                    metadata={
                        'type': 'individual_segment',
                        'length': len(dialogue.split()),
                        'segment_index': i
                    }
                )
                chunks.append(chunk)
        
        # Method 2: Grouped thematic chunks (3-5 related segments)
        current_theme = None
        current_group = []
        current_timestamps = []
        
        for i, dialogue in enumerate(dialogue_segments):
            if len(dialogue.strip()) <= 20:
                continue
                
            theme = self._classify_theme(dialogue)
            
            if theme != current_theme and current_group:
                # Save current group
                combined_content = ' '.join(current_group)
                chunk = DocumentChunk(
                    id=f"theme_group_{len(chunks)}",
                    content=combined_content,
                    theme=current_theme,
                    timestamp=current_timestamps[0] if current_timestamps else "unknown",
                    metadata={
                        'type': 'thematic_group',
                        'length': len(combined_content.split()),
                        'segment_count': len(current_group),
                        'time_span': f"{current_timestamps[0]} - {current_timestamps[-1]}" if len(current_timestamps) > 1 else current_timestamps[0] if current_timestamps else "unknown"
                    }
                )
                chunks.append(chunk)
                
                current_group = []
                current_timestamps = []
            
            current_group.append(dialogue.strip())
            current_timestamps.append(segments[i].start_time if i < len(segments) else "unknown")
            current_theme = theme
            
            # Limit group size
            if len(current_group) >= 5:
                combined_content = ' '.join(current_group)
                chunk = DocumentChunk(
                    id=f"theme_group_{len(chunks)}",
                    content=combined_content,
                    theme=current_theme,
                    timestamp=current_timestamps[0],
                    metadata={
                        'type': 'thematic_group',
                        'length': len(combined_content.split()),
                        'segment_count': len(current_group),
                        'time_span': f"{current_timestamps[0]} - {current_timestamps[-1]}"
                    }
                )
                chunks.append(chunk)
                
                current_group = []
                current_timestamps = []
        
        # Don't forget the last group
        if current_group:
            combined_content = ' '.join(current_group)
            chunk = DocumentChunk(
                id=f"theme_group_{len(chunks)}",
                content=combined_content,
                theme=current_theme,
                timestamp=current_timestamps[0] if current_timestamps else "unknown",
                metadata={
                    'type': 'thematic_group',
                    'length': len(combined_content.split()),
                    'segment_count': len(current_group),
                    'time_span': f"{current_timestamps[0]} - {current_timestamps[-1]}" if len(current_timestamps) > 1 else current_timestamps[0] if current_timestamps else "unknown"
                }
            )
            chunks.append(chunk)
        
        self.chunks = chunks
        print(f"📚 Created {len(self.chunks)} document chunks")
        
        return chunks
    
    def _classify_theme(self, text: str) -> str:
        """Classify text into thematic categories based on persona themes"""
        text_lower = text.lower()
        
        # Use persona-specific themes if available
        persona_themes = self.persona_config.get('themes', [])
        
        # Universal theme patterns
        theme_patterns = {
            'identity_background': ['name', 'years old', 'born', 'raised', 'background', 'heritage', 'ethnicity', 'culture'],
            'family_relationships': ['parents', 'family', 'mother', 'father', 'siblings', 'brother', 'sister', 'relatives'],
            'personal_journey': ['journey', 'transition', 'change', 'transformation', 'evolution', 'growth', 'discovery'],
            'relationships': ['married', 'partner', 'spouse', 'dating', 'love', 'relationship', 'friendship'],
            'challenges_struggles': ['difficult', 'hard', 'struggle', 'pain', 'challenge', 'problem', 'tough'],
            'identity_exploration': ['identity', 'who am i', 'myself', 'authentic', 'true self', 'real me'],
            'coming_out_revelation': ['came out', 'coming out', 'told', 'revealed', 'shared', 'open', 'honest'],
            'acceptance_rejection': ['accepted', 'rejection', 'support', 'understanding', 'reaction', 'response'],
            'career_work': ['work', 'job', 'career', 'profession', 'business', 'occupation'],
            'values_beliefs': ['believe', 'value', 'important', 'principle', 'faith', 'religion', 'spiritual'],
            'social_issues': ['society', 'politics', 'social', 'community', 'rights', 'justice', 'discrimination'],
            'wisdom_advice': ['advice', 'learn', 'wisdom', 'message', 'young people', 'others', 'recommend'],
            'future_goals': ['future', 'hope', 'goal', 'plan', 'want', 'dream', 'aspire'],
            'reflection_meaning': ['reflect', 'meaning', 'purpose', 'understand', 'realize', 'learned'],
            'cultural_context': ['culture', 'heritage', 'tradition', 'customs', 'language', 'country'],
            'education_learning': ['school', 'education', 'learn', 'study', 'university', 'college'],
            'health_wellness': ['health', 'medical', 'doctor', 'hospital', 'treatment', 'therapy'],
            'travel_experiences': ['travel', 'trip', 'visit', 'country', 'place', 'location'],
            'hobbies_interests': ['hobby', 'interest', 'passion', 'enjoy', 'like', 'love doing'],
            'life_lessons': ['lesson', 'learned', 'experience', 'taught', 'realized', 'understood']
        }
        
        # Score each theme
        theme_scores = {}
        
        # Check persona-specific themes first
        for theme in persona_themes:
            theme_lower = theme.lower()
            if theme_lower in text_lower:
                theme_scores[theme] = theme_scores.get(theme, 0) + 2  # Higher weight for persona themes
        
        # Check universal themes
        for theme, patterns in theme_patterns.items():
            score = sum(1 for pattern in patterns if pattern in text_lower)
            if score > 0:
                theme_scores[theme] = theme_scores.get(theme, 0) + score
        
        # Return highest scoring theme
        if theme_scores:
            return max(theme_scores, key=theme_scores.get)
        
        return 'general'
    
    def create_embeddings(self):
        """Create embeddings for all chunks using sentence transformers"""
        if not FAISS_AVAILABLE:
            print("❌ FAISS not available. Cannot create embeddings.")
            return
        
        if not self.chunks:
            print("❌ No chunks available. Process SRT file first.")
            return
        
        print("🧠 Creating embeddings for document chunks...")
        
        # Extract text content
        texts = [chunk.content for chunk in self.chunks]
        
        # Create embeddings
        embeddings = self.embeddings_model.encode(texts, show_progress_bar=True)
        
        # Store embeddings in chunks
        for i, chunk in enumerate(self.chunks):
            chunk.embedding = embeddings[i]
        
        print(f"✅ Created embeddings with dimension {embeddings.shape[1]}")
        return embeddings
    
    def build_faiss_index(self):
        """Build FAISS index for fast similarity search"""
        if not FAISS_AVAILABLE:
            print("❌ FAISS not available. Cannot build index.")
            return
        
        if not self.chunks or self.chunks[0].embedding is None:
            embeddings = self.create_embeddings()
        
        embeddings = np.array([chunk.embedding for chunk in self.chunks])
        
        # Create FAISS index
        dimension = embeddings.shape[1]
        self.faiss_index = faiss.IndexFlatIP(dimension)  # Inner product (cosine similarity)
        
        # Normalize embeddings for cosine similarity
        faiss.normalize_L2(embeddings)
        
        # Add embeddings to index
        self.faiss_index.add(embeddings.astype('float32'))
        
        print(f"🔍 Built FAISS index with {self.faiss_index.ntotal} vectors")
    
    def search_relevant_context(self, query: str, top_k: int = 5) -> List[Tuple[DocumentChunk, float]]:
        """Search for most relevant context chunks for a given query"""
        if not FAISS_AVAILABLE or self.faiss_index is None:
            print("❌ FAISS index not available. Using simple text matching.")
            return self._simple_text_search(query, top_k)
        
        # Create query embedding
        query_embedding = self.embeddings_model.encode([query])
        faiss.normalize_L2(query_embedding)
        
        # Search
        scores, indices = self.faiss_index.search(query_embedding.astype('float32'), top_k)
        
        results = []
        for i, (score, idx) in enumerate(zip(scores[0], indices[0])):
            if idx != -1:  # Valid result
                chunk = self.chunks[idx]
                results.append((chunk, float(score)))
        
        return results
    
    def _simple_text_search(self, query: str, top_k: int = 5) -> List[Tuple[DocumentChunk, float]]:
        """Fallback text-based search when FAISS is not available"""
        query_words = set(query.lower().split())
        
        scored_chunks = []
        for chunk in self.chunks:
            chunk_words = set(chunk.content.lower().split())
            overlap = len(query_words.intersection(chunk_words))
            if overlap > 0:
                score = overlap / len(query_words.union(chunk_words))
                scored_chunks.append((chunk, score))
        
        scored_chunks.sort(key=lambda x: x[1], reverse=True)
        return scored_chunks[:top_k]
    
    def generate_response_context(self, user_query: str, max_context_length: int = 1000) -> str:
        """Generate context for persona response based on user query"""
        
        # Search for relevant context
        relevant_chunks = self.search_relevant_context(user_query, top_k=3)
        
        if not relevant_chunks:
            return f"I'd be happy to share my thoughts based on my experiences."
        
        # Combine relevant context
        context_parts = []
        total_length = 0
        
        for chunk, score in relevant_chunks:
            if total_length + len(chunk.content) <= max_context_length:
                context_parts.append(f"[{chunk.theme}] {chunk.content}")
                total_length += len(chunk.content)
            else:
                # Truncate to fit
                remaining = max_context_length - total_length
                if remaining > 100:
                    truncated = chunk.content[:remaining-3] + "..."
                    context_parts.append(f"[{chunk.theme}] {truncated}")
                break
        
        return "\n\n".join(context_parts)
    
    def get_embedding_size(self) -> int:
        """Get the size of embeddings in bytes"""
        if not self.chunks or self.chunks[0].embedding is None:
            return 0
        
        # Calculate total size of all embeddings
        total_size = 0
        for chunk in self.chunks:
            if chunk.embedding is not None:
                total_size += chunk.embedding.nbytes
        
        return total_size
    
    def save_to_directory(self, directory_path: str):
        """Save the RAG system to a directory"""
        directory = Path(directory_path)
        directory.mkdir(parents=True, exist_ok=True)
        
        # Save chunks
        chunks_data = []
        for chunk in self.chunks:
            chunk_dict = {
                'id': chunk.id,
                'content': chunk.content,
                'theme': chunk.theme,
                'timestamp': chunk.timestamp,
                'metadata': chunk.metadata
            }
            if chunk.embedding is not None:
                chunk_dict['embedding'] = chunk.embedding.tolist()
            chunks_data.append(chunk_dict)
        
        with open(directory / "chunks.json", 'w') as f:
            json.dump(chunks_data, f, indent=2)
        
        # Save FAISS index
        if self.faiss_index:
            faiss.write_index(self.faiss_index, str(directory / "faiss_index"))
        
        # Save persona context
        with open(directory / "persona_context.json", 'w') as f:
            json.dump(self.persona_context, f, indent=2)
        
        print(f"💾 Saved RAG system to {directory}")
    
    def load_from_directory(self, directory_path: str):
        """Load the RAG system from a directory"""
        directory = Path(directory_path)
        
        # Load chunks
        chunks_file = directory / "chunks.json"
        if chunks_file.exists():
            with open(chunks_file, 'r') as f:
                chunks_data = json.load(f)
            
            self.chunks = []
            for chunk_data in chunks_data:
                chunk = DocumentChunk(
                    id=chunk_data['id'],
                    content=chunk_data['content'],
                    theme=chunk_data['theme'],
                    timestamp=chunk_data['timestamp'],
                    metadata=chunk_data['metadata']
                )
                if 'embedding' in chunk_data:
                    chunk.embedding = np.array(chunk_data['embedding'])
                self.chunks.append(chunk)
        
        # Load FAISS index
        faiss_file = directory / "faiss_index"
        if faiss_file.exists() and FAISS_AVAILABLE:
            self.faiss_index = faiss.read_index(str(faiss_file))
            self.embeddings_model = SentenceTransformer(self.model_name)
        
        # Load persona context
        context_file = directory / "persona_context.json"
        if context_file.exists():
            with open(context_file, 'r') as f:
                self.persona_context = json.load(f)
        
        print(f"📂 Loaded RAG system from {directory}")

def create_persona_chatbot_prompt(user_query: str, context: str, persona_config: Dict[str, Any]) -> str:
    """Create a comprehensive prompt for any persona chatbot"""
    
    name = persona_config.get('name', 'Unknown')
    identity = persona_config.get('identity', 'Interview participant')
    communication_style = persona_config.get('communication_style', 'Conversational')
    personality_traits = persona_config.get('personality_traits', [])
    values_beliefs = persona_config.get('values_beliefs', [])
    
    traits_text = "\n".join([f"- {trait}" for trait in personality_traits]) if personality_traits else "- Authentic and genuine"
    values_text = "\n".join([f"- {value}" for value in values_beliefs]) if values_beliefs else "- Personal values and beliefs"
    
    return f"""You are {name}, {identity}. You are sharing your authentic life story and perspective based on your actual interview.

**Your Background:**
{persona_config.get('background_summary', 'You are sharing your personal experiences and insights.')}

**Your Personality:**
{traits_text}

**Your Values and Beliefs:**
{values_text}

**Your Communication Style:**
{communication_style}

**Relevant Context from Your Story:**
{context}

**User's Question:** {user_query}

**Instructions:**
- Respond as {name} in first person
- Draw from your actual experiences shared in the context above
- Be authentic to your voice and communication style
- Offer wisdom and perspective based on your journey
- Show empathy and understanding
- Keep responses conversational and genuine
- If the question isn't directly about your experiences, relate it to your values and worldview

**Your Response:**"""

if __name__ == "__main__":
    # Test the universal RAG system
    print("🚀 Testing Universal RAG System...")
    
    # Example persona config
    test_config = {
        'name': 'Test Person',
        'identity': 'Test interview participant',
        'themes': ['identity', 'family', 'work'],
        'personality_traits': ['thoughtful', 'authentic'],
        'communication_style': 'Conversational and warm'
    }
    
    rag = UniversalRAGSystem('test_person', test_config)
    
    # Test with a sample SRT file if available
    test_srt = './data/Lori Song.srt'  # Use existing file for testing
    if Path(test_srt).exists():
        chunks = rag.process_srt_file(test_srt)
        
        if FAISS_AVAILABLE:
            rag.create_embeddings()
            rag.build_faiss_index()
            
            # Test search
            test_query = "Tell me about your background"
            results = rag.search_relevant_context(test_query, top_k=2)
            
            print(f"\n🔍 Test query: {test_query}")
            for i, (chunk, score) in enumerate(results):
                print(f"  {i+1}. [{chunk.theme}] (score: {score:.3f})")
                print(f"     {chunk.content[:100]}...")
        
        print(f"\n✅ Universal RAG system ready with {len(chunks)} chunks")
    else:
        print("❌ Test SRT file not found") 