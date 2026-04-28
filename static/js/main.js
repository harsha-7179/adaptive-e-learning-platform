// ============================================
// EduConnect - Main JavaScript
// ============================================

// Mobile Navigation Toggle
document.addEventListener('DOMContentLoaded', function() {
    const navToggle = document.getElementById('navToggle');
    const navMenu = document.getElementById('navMenu');
    
    if (navToggle && navMenu) {
        navToggle.addEventListener('click', function() {
            navMenu.classList.toggle('active');
        });
        document.addEventListener('click', function(e) {
            if (!navToggle.contains(e.target) && !navMenu.contains(e.target)) {
                navMenu.classList.remove('active');
            }
        });
        navMenu.querySelectorAll('.nav-link').forEach(link => {
            link.addEventListener('click', () => navMenu.classList.remove('active'));
        });
    }
    
    document.querySelectorAll('.alert').forEach(alert => {
        setTimeout(() => {
            alert.style.opacity = '0';
            alert.style.transform = 'translateY(-10px)';
            setTimeout(() => alert.remove(), 300);
        }, 5000);
    });

    initAiInsights();

    const aiInput = document.getElementById('aiInput');
    if (aiInput) {
        aiInput.addEventListener('keydown', function(e) {
            if (e.key === 'Enter') sendAiMessage();
        });
    }
});

// ============================================
// AI Floating Chatbot
// ============================================
function toggleAiChat() {
    const box = document.getElementById('aiChatBox');
    const icon = document.getElementById('aiFabIcon');
    if (!box) return;
    const isOpen = box.classList.contains('open');
    if (isOpen) {
        box.classList.remove('open');
        icon.className = 'fas fa-robot';
    } else {
        box.classList.add('open');
        icon.className = 'fas fa-times';
        document.getElementById('aiInput').focus();
    }
}

function sendAiMessage(overrideText) {
    const input = document.getElementById('aiInput');
    const messages = document.getElementById('aiMessages');
    const text = overrideText !== undefined ? overrideText : input.value.trim();
    if (!text) return;

    // Remove any existing quick-reply chips
    const oldChips = document.getElementById('aiQuickReplies');
    if (oldChips) oldChips.remove();

    // Add user message bubble
    messages.innerHTML += `<div class="ai-msg ai-msg-user"><div class="ai-bubble">${escapeHtml(text)}</div></div>`;
    if (input) input.value = '';
    messages.scrollTop = messages.scrollHeight;

    // Typing indicator
    const typingId = 'ai-typing-' + Date.now();
    messages.innerHTML += `<div class="ai-msg ai-msg-bot ai-typing" id="${typingId}"><div class="ai-bubble"><span class="ai-dot"></span><span class="ai-dot"></span><span class="ai-dot"></span></div></div>`;
    messages.scrollTop = messages.scrollHeight;

    fetch('/api/ai-chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text })
    })
    .then(r => r.json())
    .then(data => {
        const typing = document.getElementById(typingId);
        if (typing) typing.remove();

        const bubble = document.createElement('div');
        bubble.className = 'ai-msg ai-msg-bot';
        bubble.innerHTML = `<div class="ai-bubble">${formatAiText(data.response)}</div>`;
        messages.appendChild(bubble);
        messages.scrollTop = messages.scrollHeight;

        // Render quick reply chips if provided
        if (data.quick_replies && data.quick_replies.length) {
            renderQuickReplies(data.quick_replies);
        }
        messages.scrollTop = messages.scrollHeight;
    })
    .catch(() => {
        const typing = document.getElementById(typingId);
        if (typing) typing.remove();
        messages.innerHTML += `<div class="ai-msg ai-msg-bot"><div class="ai-bubble">Sorry, something went wrong. Please try again! 😅</div></div>`;
        messages.scrollTop = messages.scrollHeight;
    });
}

function renderQuickReplies(chips) {
    const messages = document.getElementById('aiMessages');
    const wrap = document.createElement('div');
    wrap.id = 'aiQuickReplies';
    wrap.className = 'ai-quick-replies';
    chips.forEach(label => {
        const btn = document.createElement('button');
        btn.className = 'ai-chip';
        btn.textContent = label;
        btn.onclick = function() {
            wrap.remove();
            sendAiMessage(label);
        };
        wrap.appendChild(btn);
    });
    messages.appendChild(wrap);
    messages.scrollTop = messages.scrollHeight;
}

// Convert **bold** and \n in AI text to HTML
function formatAiText(str) {
    return escapeHtml(str)
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n/g, '<br>');
}

function escapeHtml(str) {
    const d = document.createElement('div');
    d.appendChild(document.createTextNode(str));
    return d.innerHTML;
}

// ============================================
// AI Insights Typewriter (Student Dashboard)
// ============================================
function initAiInsights() {
    const insights = [
        { id: 'aiInsight1', text: "Your learning pace is above average — you're engaging 23% more than similar learners!" },
        { id: 'aiInsight2', text: "Tip: Learners who complete daily quizzes improve their scores by 40% within 2 weeks." },
        { id: 'aiInsight3', text: "Goal: Enroll in one more course to unlock your full learning potential this month." },
    ];
    insights.forEach((item, idx) => {
        const el = document.getElementById(item.id);
        if (!el) return;
        let i = 0;
        el.textContent = '';
        setTimeout(function type() {
            if (i < item.text.length) {
                el.textContent += item.text[i++];
                setTimeout(type, 22);
            }
        }, idx * 900 + 400);
    });
}
