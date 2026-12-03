"""OpenAI provider: PLACEHOLDER.

To enable it, implement the three interfaces from app/ai/base.py in this
package, e.g.:
  * OpenAIAnalyzer(ConversationAnalyzer): an audio-capable model with
    structured outputs, reusing ANALYZER_SYSTEM + analyzer_context_block from
    app/ai/prompts.py.
  * OpenAIRealtimeAssistant(PrivateAssistant): OpenAI Realtime API over
    WebSocket; map audio deltas -> AssistantEvent("audio"), speech-started ->
    AssistantEvent("interrupted"), function calls -> AssistantTools.
  * OpenAIInsights(InsightsEngine).
Then register them in app/ai/factory.py and set AI_PROVIDER=openai. No other
code changes are needed.
"""
