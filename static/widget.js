/**
 * AI Chatbot Widget v1.1
 * - Fixed: nu mai iese din pagină
 * - Personalizare completă per client (culori, emoji, nume)
 * 
 * Embed cu: <script src="http://localhost:8000/widget.js" data-client-id="CLIENT_ID"></script>
 */

(function() {
    'use strict';

    // Configurare
    const scriptTag = document.currentScript || document.querySelector('script[data-client-id]');
    const scriptSrc = scriptTag?.src || '';
    const API_URL = window.CHATBOT_API_URL || 
        (scriptSrc ? scriptSrc.replace(/\/static\/widget\.js.*$/, '').replace(/\/widget\.js.*$/, '') : '') ||
        'https://api.flowzyai.ro';  // Production fallback
    const CLIENT_ID = scriptTag?.getAttribute('data-client-id') || window.CHATBOT_CLIENT_ID;

    if (!CLIENT_ID) {
        console.error('❌ Chatbot: data-client-id lipsește!');
        return;
    }

    // Safe localStorage helpers (for incognito mode compatibility)
    function safeGetItem(key) {
        try { return localStorage.getItem(key); } 
        catch { return null; }
    }

    function safeSetItem(key, value) {
        try { localStorage.setItem(key, value); } 
        catch { /* Ignore - incognito mode */ }
    }

    // State
    let sessionId = safeGetItem(`chatbot_${CLIENT_ID}_session`) || null;
    let config = null;
    let isOpen = false;
    let isLoading = false;

    // Fetch config
    async function fetchConfig() {
        try {
            const res = await fetch(`${API_URL}/api/widget-config/${CLIENT_ID}`);
            if (!res.ok) throw new Error('Config error');
            config = await res.json();
            return config;
        } catch (e) {
            console.error('Chatbot config error:', e);
            config = {
                business_name: 'Asistent',
                bot_name: 'Bot',
                bot_avatar: '🤖',
                welcome_message: 'Bună! Cu ce te pot ajuta?',
                primary_color: '#10b981',
                header_title: 'Chat'
            };
            return config;
        }
    }

    // Send message
    async function sendMessage(message) {
        try {
            const res = await fetch(`${API_URL}/api/chat/${CLIENT_ID}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message, session_id: sessionId })
            });
            const data = await res.json();
            if (data.session_id) {
                sessionId = data.session_id;
                safeSetItem(`chatbot_${CLIENT_ID}_session`, sessionId);
            }
            return data;
        } catch (e) {
            return { success: false, message: 'Eroare de conexiune. Încearcă din nou.' };
        }
    }

    // Create Widget
    function createWidget() {
        const primaryColor = config.primary_color || '#10b981';
        const botAvatar = config.bot_avatar || '🤖';
        const botName = config.bot_name || 'Asistent';
        const headerTitle = config.header_title || config.business_name || 'Chat';
        
        // CSS - FIXED positioning
        const style = document.createElement('style');
        style.textContent = `
            @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');
            
            #cb-widget {
                --cb-primary: ${primaryColor};
                --cb-primary-dark: color-mix(in srgb, ${primaryColor} 80%, black);
                position: fixed;
                bottom: 24px;
                right: 24px;
                z-index: 999999;
                font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            }

            #cb-toggle {
                width: 64px;
                height: 64px;
                border-radius: 50%;
                background: var(--cb-primary);
                border: none;
                cursor: pointer;
                box-shadow: 0 4px 20px rgba(0,0,0,0.25);
                display: flex;
                align-items: center;
                justify-content: center;
                transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
                position: relative;
            }

            #cb-toggle:hover {
                transform: scale(1.08);
                box-shadow: 0 6px 25px rgba(0,0,0,0.3);
            }

            #cb-toggle svg {
                width: 28px;
                height: 28px;
                fill: white;
                transition: transform 0.3s;
            }

            #cb-toggle.open svg {
                transform: rotate(90deg);
            }

            /* FIXED: Window positioning - stays within viewport */
            #cb-window {
                position: fixed;
                bottom: 100px;
                right: 24px;
                width: 380px;
                height: 550px;
                max-height: calc(100vh - 140px);
                background: white;
                border-radius: 20px;
                box-shadow: 0 10px 50px rgba(0,0,0,0.2);
                display: flex;
                flex-direction: column;
                overflow: hidden;
                opacity: 0;
                transform: translateY(20px) scale(0.95);
                pointer-events: none;
                transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            }

            #cb-window.open {
                opacity: 1;
                transform: translateY(0) scale(1);
                pointer-events: auto;
            }

            #cb-header {
                background: linear-gradient(135deg, var(--cb-primary) 0%, var(--cb-primary-dark) 100%);
                color: white;
                padding: 18px 20px;
                display: flex;
                align-items: center;
                gap: 12px;
                flex-shrink: 0;
            }

            #cb-avatar {
                width: 44px;
                height: 44px;
                background: rgba(255,255,255,0.2);
                border-radius: 50%;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 24px;
            }

            #cb-header-info h3 {
                margin: 0;
                font-size: 16px;
                font-weight: 600;
            }

            #cb-header-info p {
                margin: 2px 0 0;
                font-size: 12px;
                opacity: 0.9;
            }

            #cb-close {
                margin-left: auto;
                background: rgba(255,255,255,0.15);
                border: none;
                color: white;
                width: 32px;
                height: 32px;
                border-radius: 50%;
                cursor: pointer;
                display: flex;
                align-items: center;
                justify-content: center;
                transition: background 0.2s;
            }

            #cb-close:hover {
                background: rgba(255,255,255,0.25);
            }

            #cb-messages {
                flex: 1;
                overflow-y: auto;
                padding: 20px;
                display: flex;
                flex-direction: column;
                gap: 16px;
                background: #f8fafc;
            }

            .cb-msg {
                max-width: 85%;
                animation: msgIn 0.3s ease-out;
            }

            @keyframes msgIn {
                from { opacity: 0; transform: translateY(10px); }
                to { opacity: 1; transform: translateY(0); }
            }

            .cb-msg.user {
                align-self: flex-end;
            }

            .cb-msg.bot {
                align-self: flex-start;
            }

            .cb-msg-content {
                padding: 14px 18px;
                border-radius: 20px;
                font-size: 14px;
                line-height: 1.5;
                word-wrap: break-word;
            }

            .cb-msg.user .cb-msg-content {
                background: var(--cb-primary);
                color: white;
                border-bottom-right-radius: 6px;
            }

            .cb-msg.bot .cb-msg-content {
                background: white;
                color: #1e293b;
                border-bottom-left-radius: 6px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.06);
            }

            .cb-msg-name {
                font-size: 11px;
                font-weight: 600;
                color: var(--cb-primary);
                margin-bottom: 6px;
                padding-left: 4px;
            }

            .cb-typing {
                display: flex;
                gap: 5px;
                padding: 14px 18px;
                background: white;
                border-radius: 20px;
                border-bottom-left-radius: 6px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.06);
                align-self: flex-start;
            }

            .cb-typing span {
                width: 8px;
                height: 8px;
                background: #94a3b8;
                border-radius: 50%;
                animation: typing 1.4s infinite ease-in-out;
            }

            .cb-typing span:nth-child(2) { animation-delay: 0.2s; }
            .cb-typing span:nth-child(3) { animation-delay: 0.4s; }

            @keyframes typing {
                0%, 60%, 100% { transform: translateY(0); opacity: 0.5; }
                30% { transform: translateY(-6px); opacity: 1; }
            }

            #cb-input-area {
                padding: 16px 20px;
                background: white;
                border-top: 1px solid #e2e8f0;
                display: flex;
                gap: 12px;
                align-items: center;
                flex-shrink: 0;
            }

            #cb-input {
                flex: 1;
                border: 2px solid #e2e8f0;
                border-radius: 25px;
                padding: 12px 20px;
                font-size: 14px;
                outline: none;
                transition: border-color 0.2s;
                font-family: inherit;
            }

            #cb-input:focus {
                border-color: var(--cb-primary);
            }

            #cb-input::placeholder {
                color: #94a3b8;
            }

            #cb-send {
                width: 48px;
                height: 48px;
                border-radius: 50%;
                background: var(--cb-primary);
                border: none;
                cursor: pointer;
                display: flex;
                align-items: center;
                justify-content: center;
                transition: all 0.2s;
                flex-shrink: 0;
            }

            #cb-send:hover:not(:disabled) {
                background: var(--cb-primary-dark);
                transform: scale(1.05);
            }

            #cb-send:disabled {
                background: #cbd5e1;
                cursor: not-allowed;
            }

            #cb-send svg {
                width: 20px;
                height: 20px;
                fill: white;
                margin-left: 2px;
            }

            #cb-powered {
                text-align: center;
                padding: 8px;
                font-size: 10px;
                color: #94a3b8;
                background: white;
                flex-shrink: 0;
            }

            #cb-powered a:hover {
                text-decoration: underline;
            }

            /* Mobile responsive - FIXED */
            @media (max-width: 480px) {
                #cb-widget {
                    bottom: 16px;
                    right: 16px;
                }
                #cb-toggle {
                    width: 56px;
                    height: 56px;
                }
                #cb-window {
                    width: calc(100vw - 32px);
                    height: calc(100vh - 100px);
                    max-height: calc(100vh - 100px);
                    right: 16px;
                    bottom: 88px;
                    border-radius: 16px;
                }
            }
        `;
        document.head.appendChild(style);

        // HTML
        const container = document.createElement('div');
        container.id = 'cb-widget';
        container.innerHTML = `
            <div id="cb-window">
                <div id="cb-header">
                    <div id="cb-avatar">${botAvatar}</div>
                    <div id="cb-header-info">
                        <h3>${headerTitle}</h3>
                        <p>🟢 Online • Răspunde instant</p>
                    </div>
                    <button id="cb-close">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                            <path d="M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/>
                        </svg>
                    </button>
                </div>
                <div id="cb-messages"></div>
                <div id="cb-input-area">
                    <input type="text" id="cb-input" placeholder="Scrie un mesaj..." />
                    <button id="cb-send">
                        <svg viewBox="0 0 24 24">
                            <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z"/>
                        </svg>
                    </button>
                </div>
                <div id="cb-powered">
                    Powered by <a href="https://flowzyai.ro" target="_blank" style="color: #3b82f6; text-decoration: none; font-weight: bold;">FlowzyAI</a>
                </div>
            </div>
            <button id="cb-toggle">
                <svg viewBox="0 0 24 24">
                    <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm0 14H6l-2 2V4h16v12z"/>
                </svg>
            </button>
        `;
        document.body.appendChild(container);

        // Elements
        const toggle = document.getElementById('cb-toggle');
        const windowEl = document.getElementById('cb-window');
        const close = document.getElementById('cb-close');
        const messages = document.getElementById('cb-messages');
        const input = document.getElementById('cb-input');
        const send = document.getElementById('cb-send');

        // Add welcome message
        addMessage(config.welcome_message, 'bot');

        // Events
        toggle.addEventListener('click', () => {
            isOpen = !isOpen;
            windowEl.classList.toggle('open', isOpen);
            toggle.classList.toggle('open', isOpen);
            if (isOpen) input.focus();
        });

        close.addEventListener('click', () => {
            isOpen = false;
            windowEl.classList.remove('open');
            toggle.classList.remove('open');
        });

        send.addEventListener('click', handleSend);
        input.addEventListener('keypress', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSend();
            }
        });

        async function handleSend() {
            const text = input.value.trim();
            if (!text || isLoading) return;

            input.value = '';
            isLoading = true;
            send.disabled = true;

            addMessage(text, 'user');
            const typingEl = showTyping();

            const response = await sendMessage(text);

            removeTyping(typingEl);
            addMessage(response.message, 'bot');

            isLoading = false;
            send.disabled = false;
            input.focus();
        }

        function addMessage(text, type) {
            const msg = document.createElement('div');
            msg.className = `cb-msg ${type}`;
            
            if (type === 'bot') {
                msg.innerHTML = `
                    <div class="cb-msg-name">${botAvatar} ${botName}</div>
                    <div class="cb-msg-content">${escapeHtml(text)}</div>
                `;
            } else {
                msg.innerHTML = `<div class="cb-msg-content">${escapeHtml(text)}</div>`;
            }
            
            messages.appendChild(msg);
            messages.scrollTop = messages.scrollHeight;
        }

        function showTyping() {
            const typing = document.createElement('div');
            typing.className = 'cb-typing';
            typing.id = 'cb-typing-indicator';
            typing.innerHTML = '<span></span><span></span><span></span>';
            messages.appendChild(typing);
            messages.scrollTop = messages.scrollHeight;
            return typing;
        }

        function removeTyping(el) {
            if (el && el.parentNode) el.remove();
        }

        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }
    }

    // Init
    async function init() {
        await fetchConfig();
        createWidget();
        console.log(`✅ Chatbot loaded for: ${CLIENT_ID}`);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
