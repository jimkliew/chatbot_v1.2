"""
Enterprise Multi-Persona Streamlit Interface
Professional interface for managing and chatting with multiple personas
"""

import streamlit as st
import sys
from pathlib import Path
import time
from typing import Dict, Any

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from core.config_manager import ConfigManager
from core.persona_manager import PersonaManager
from core.universal_rag_system import create_persona_chatbot_prompt
import anthropic
import os

# Page configuration
st.set_page_config(
    page_title="Enterprise Multi-Persona Chatbot",
    page_icon="🌟",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize system
@st.cache_resource(ttl=60)  # Cache for 60 seconds to allow for persona updates
def initialize_system():
    config_manager = ConfigManager()
    persona_manager = PersonaManager(config_manager)
    return config_manager, persona_manager

config_manager, persona_manager = initialize_system()

def main():
    st.title("🌟 Enterprise Multi-Persona Chatbot System")
    st.markdown("---")
    
    # Sidebar for navigation
    with st.sidebar:
        st.header("Navigation")
        page = st.selectbox(
            "Choose a page:",
            ["Chat", "Persona Management", "System Monitoring", "Configuration"]
        )
    
    # Page routing
    if page == "Chat":
        show_chat_page()
    elif page == "Persona Management":
        show_persona_management_page()
    elif page == "System Monitoring":
        show_monitoring_page()
    elif page == "Configuration":
        show_configuration_page()

def show_chat_page():
    """Main chat interface"""
    st.header("💬 Chat with Personas")
    
    # Add refresh button
    if st.button("🔄 Refresh Personas", help="Refresh the persona list"):
        st.cache_resource.clear()
        st.rerun()
    
    # Persona selection
    personas = persona_manager.list_personas()
    
    if not personas:
        st.warning("No personas available. Please add some personas first.")
        return
    
    # Create two columns
    col1, col2 = st.columns([1, 2])
    
    with col1:
        st.subheader("Select Persona")
        
        # Persona selection
        selected_persona_id = st.selectbox(
            "Choose who you'd like to chat with:",
            options=[p['id'] for p in personas],
            format_func=lambda x: next(p['display_name'] for p in personas if p['id'] == x)
        )
        
        # Persona info
        if selected_persona_id:
            persona = persona_manager.get_persona(selected_persona_id)
            if persona:
                st.info(f"**Name:** {persona.persona_config.get('name', 'Unknown')}")
                st.info(f"**Identity:** {persona.persona_config.get('identity', 'Unknown')}")
                st.info(f"**Themes:** {', '.join(persona.persona_config.get('themes', [])[:3])}")
                
                # Sample questions
                st.subheader("Sample Questions")
                sample_questions = persona.persona_config.get('sample_questions', [])
                for i, question in enumerate(sample_questions[:3]):
                    if st.button(f"Q{i+1}: {question[:50]}...", key=f"q_{selected_persona_id}_{i}"):
                        st.session_state.user_input = question
    
    with col2:
        st.subheader("Chat Interface")
        
        # Initialize chat history
        if 'chat_history' not in st.session_state:
            st.session_state.chat_history = {}
        
        if selected_persona_id not in st.session_state.chat_history:
            st.session_state.chat_history[selected_persona_id] = []
        
        # Chat input
        user_input = st.text_input(
            "Your message:",
            key="user_input",
            placeholder="Ask me anything..."
        )
        
        # Send button
        if st.button("Send", type="primary"):
            if user_input and selected_persona_id:
                process_chat_message(selected_persona_id, user_input)
        
        # Display chat history
        st.subheader("Conversation History")
        for message in st.session_state.chat_history[selected_persona_id]:
            if message['role'] == 'user':
                st.write(f"**You:** {message['content']}")
            else:
                st.write(f"**{persona.persona_config.get('name', 'Assistant')}:** {message['content']}")
        
        # Clear chat button
        if st.button("Clear Chat"):
            st.session_state.chat_history[selected_persona_id] = []
            st.rerun()

def process_chat_message(persona_id: str, user_message: str):
    """Process a chat message and generate response"""
    
    # Get persona
    persona = persona_manager.get_persona(persona_id)
    if not persona:
        st.error("Persona not found")
        return
    
    # Add user message to history
    if persona_id not in st.session_state.chat_history:
        st.session_state.chat_history[persona_id] = []
    
    st.session_state.chat_history[persona_id].append({
        'role': 'user',
        'content': user_message,
        'timestamp': time.time()
    })
    
    # Generate response
    with st.spinner("Generating response..."):
        try:
            # Get relevant context
            context = persona.generate_response_context(user_message)
            
            # Create prompt
            prompt = create_persona_chatbot_prompt(user_message, context, persona.persona_config)
            
            # Call Claude API
            api_key = os.getenv('ANTHROPIC_API_KEY')
            if not api_key:
                st.error("ANTHROPIC_API_KEY not found")
                return
            
            client = anthropic.Anthropic(api_key=api_key)
            response = client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=1000,
                temperature=0.1,  # Consistent with config
                messages=[{"role": "user", "content": prompt}]
            )
            
            bot_response = response.content[0].text
            
            # Add bot response to history
            st.session_state.chat_history[persona_id].append({
                'role': 'assistant',
                'content': bot_response,
                'timestamp': time.time()
            })
            
            # Record metrics
            persona_manager.monitoring.record_request(persona_id, True, 0.0)
            
        except Exception as e:
            st.error(f"Error generating response: {e}")
            persona_manager.monitoring.record_request(persona_id, False, 0.0)
    
    st.rerun()

def show_persona_management_page():
    """Persona management interface"""
    st.header("👥 Persona Management")
    
    # Display personas
    personas = persona_manager.list_personas()
    
    if personas:
        st.subheader("Active Personas")
        
        # Create a table
        persona_data = []
        for persona in personas:
            persona_data.append([
                persona['display_name'],
                persona['status'],
                persona['chunk_count'],
                persona['created_date']
            ])
        
        st.table({
            "Name": [p[0] for p in persona_data],
            "Status": [p[1] for p in persona_data],
            "Chunks": [p[2] for p in persona_data],
            "Created": [p[3] for p in persona_data]
        })
        
        # Actions
        st.subheader("Actions")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            if st.button("Refresh All"):
                st.rerun()
        
        with col2:
            if st.button("View Statistics"):
                show_persona_stats()
        
        with col3:
            if st.button("Export Data"):
                export_persona_data()
    else:
        st.info("No personas found. Use the build script to create personas from SRT files.")

def show_persona_stats():
    """Show persona statistics"""
    stats = persona_manager.get_persona_stats()
    
    st.subheader("System Statistics")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("Total Personas", stats['total_personas'])
    
    with col2:
        st.metric("Active Personas", stats['active_personas'])
    
    with col3:
        st.metric("Total Chunks", stats['total_chunks'])
    
    with col4:
        st.metric("Total Tokens", f"{stats['total_tokens_used']:,}")

def show_monitoring_page():
    """System monitoring interface"""
    st.header("📊 System Monitoring")
    
    # Get metrics
    metrics = persona_manager.monitoring.get_metrics()
    
    # Display metrics
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("Total Requests", metrics.total_requests)
    
    with col2:
        st.metric("Success Rate", f"{(metrics.successful_requests / max(metrics.total_requests, 1) * 100):.1f}%")
    
    with col3:
        st.metric("Avg Response Time", f"{metrics.average_response_time:.2f}s")
    
    with col4:
        st.metric("Total Tokens Used", f"{metrics.total_tokens_used:,}")
    
    # Prometheus metrics
    st.subheader("Prometheus Metrics")
    st.info("Metrics are available at http://localhost:9090")
    
    # System health
    st.subheader("System Health")
    
    # Check system components
    health_checks = {
        "Persona Manager": persona_manager is not None,
        "Claude API": os.getenv('ANTHROPIC_API_KEY') is not None,
        "Storage Directory": Path(config_manager.get_config().storage.personas_dir).exists(),
        "Active Personas": len(persona_manager.personas) > 0
    }
    
    for component, status in health_checks.items():
        if status:
            st.success(f"✅ {component}")
        else:
            st.error(f"❌ {component}")

def show_configuration_page():
    """Configuration management interface"""
    st.header("⚙️ Configuration")
    
    config = config_manager.get_config()
    
    # Display current configuration
    st.subheader("Current Configuration")
    
    # System config
    st.write("**System Configuration:**")
    st.json({
        "embedding_model": config.system.embedding_model,
        "max_context_length": config.system.max_context_length,
        "top_k_results": config.system.top_k_results,
        "chunk_size": config.system.chunk_size,
        "overlap_size": config.system.overlap_size
    })
    
    # API config
    st.write("**API Configuration:**")
    st.json({
        "max_tokens": config.api.max_tokens,
        "temperature": config.api.temperature,
        "timeout_seconds": config.api.timeout_seconds,
        "retry_attempts": config.api.retry_attempts
    })
    
    # Storage config
    st.write("**Storage Configuration:**")
    st.json({
        "personas_dir": config.storage.personas_dir,
        "cache_dir": config.storage.cache_dir,
        "logs_dir": config.storage.logs_dir,
        "temp_dir": config.storage.temp_dir
    })
    
    # Monitoring config
    st.write("**Monitoring Configuration:**")
    st.json({
        "enable_prometheus": config.monitoring.enable_prometheus,
        "enable_sentry": config.monitoring.enable_sentry,
        "log_level": config.monitoring.log_level,
        "metrics_port": config.monitoring.metrics_port
    })

def export_persona_data():
    """Export persona data"""
    st.info("Export functionality would be implemented here")
    # This would export persona data to various formats (JSON, CSV, etc.)

if __name__ == "__main__":
    main() 