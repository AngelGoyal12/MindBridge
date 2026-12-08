
import React, { useState, useRef, useEffect } from "react";
import { Send, Bot, User, Sparkles, BookOpen, ArrowLeft } from "lucide-react";
import { NavLink } from "react-router-dom";
import "./Chatbot.css";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const suggestions = [
  "What are the hostel rules?",
  "What is the attendance policy?",
  "Explain the student discipline policy.",
  "What are the library rules?",
];

const Chatbot = () => {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Hello! I'm your MindBridge University Assistant. I can help you understand university policies, hostel guidelines and student support information. What would you like to know?",
      sources: [],
    },
  ]);

  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);

  
useEffect(() => {
  if (messages.length > 1 || loading) {
    bottomRef.current?.scrollIntoView({
  behavior: "smooth",
  block: "nearest",
});
  }
}, [messages, loading]);


  const sendMessage = async (text = question) => {
    if (!text.trim() || loading) return;

    const userQuestion = text.trim();

    setMessages((prev) => [
      ...prev,
      { role: "user", content: userQuestion },
    ]);

    setQuestion("");
    setLoading(true);

    try {
      const response = await fetch(
        "http://127.0.0.1:8000/api/v1/chatbot/ask",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
  question: userQuestion,
  chat_history: messages
    .filter((message) =>
      ["user", "assistant"].includes(message.role)
    )
    .slice(-6)
    .map((message) => ({
      role: message.role,
      content: message.content,
    })),
}),
        }
      );

      const data = await response.json();
      console.log("CHATBOT API RESPONSE:", data);

      if (!response.ok) {
        throw new Error(data.detail || "Unable to get an answer.");
      }

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content:
  typeof data.answer === "string"
    ? data.answer
    : data.answer?.answer || "Unable to display the response.",
          sources: data.sources || [],
        },
      ]);
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: error.message || "Unable to connect. Please try again.",
          sources: [],
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="chatbot-page">
      <div className="chatbot-container">
        <NavLink to="/dashboard/student" className="chatbot-back">
          <ArrowLeft size={17} /> Back to dashboard
        </NavLink>

        <section className="chatbot-card">
          <header className="chatbot-header">
            <div className="chatbot-brand-icon">
              <Sparkles size={23} />
            </div>

            <div className="chatbot-header-text">
              <h1>MindBridge AI</h1>
              <p>
                <span className="chatbot-online-dot" />
                University support assistant
              </p>
            </div>

            <span className="chatbot-ai-label">AI POWERED</span>
          </header>

          <div className="chatbot-welcome">
            <span className="chatbot-eyebrow">
              YOUR UNIVERSITY COMPANION
            </span>
            <h2>Questions are welcome. <em>Always.</em></h2>
            <p>
              Ask about university policies, hostel guidelines and
              student support. Answers are based on available documents.
            </p>
          </div>

          <div className="chatbot-messages">
            {messages.map((message, index) => (
              <div
                key={index}
                className={`chat-message ${
                  message.role === "user" ? "user-message" : "ai-message"
                }`}
              >
                <div className="chat-avatar">
                  {message.role === "user" ? (
                    <User size={18} />
                  ) : (
                    <Bot size={19} />
                  )}
                </div>

                <div className="chat-message-content">
                  <span className="chat-sender">
                    {message.role === "user" ? "You" : "MindBridge AI"}
                  </span>

                  <div className="chat-markdown">
  <ReactMarkdown remarkPlugins={[remarkGfm]}>
  {message.content.replace(/<br\s*\/?>/gi, "\n")
    .replace(/\\n/g, "\n")}
</ReactMarkdown>
</div>

                  {message.sources?.length > 0 && (
                    <div className="chat-sources">
                      <span className="chat-sources-heading">
                        <BookOpen size={14} /> SOURCES
                      </span>

                      {message.sources.map((source, i) => (
                        <div className="chat-source-item" key={i}>
                          {source.document} · Page {source.page}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="chat-message ai-message">
                <div className="chat-avatar">
                  <Bot size={19} />
                </div>
                <div className="chat-message-content">
                  <span className="chat-sender">MindBridge AI</span>
                  <p className="typing-indicator">Thinking...</p>
                </div>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          {messages.length === 1 && (
            <div className="chat-suggestions">
              <span>TRY ASKING</span>
              <div>
                {suggestions.map((item) => (
                  <button
                    key={item}
                    onClick={() => sendMessage(item)}
                    disabled={loading}
                  >
                    {item} ↗
                  </button>
                ))}
              </div>
            </div>
          )}

          <form
            className="chatbot-input-area"
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
          >
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask your university-related question..."
              disabled={loading}
              aria-label="Ask MindBridge AI"
            />

            <button
              type="submit"
              disabled={loading || !question.trim()}
              aria-label="Send message"
            >
              <Send size={18} />
              Send
            </button>
          </form>

          <p className="chatbot-disclaimer">
            AI-generated guidance based on available documents.
            Please verify important decisions with authorized university staff.
          </p>
        </section>
      </div>
    </main>
  );
};

export default Chatbot;
