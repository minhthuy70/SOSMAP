/**
 * SOSMAP AI Assistant UI Controller
 * Mirrors D:\CNTT2311\HK9\DOAN4\ai-coding-tutor frontend features
 * Integrated natively into SOSMAP (Vanilla HTML/CSS/JS)
 */
(function (global) {
  'use strict';

  var STORAGE_CONVS = 'sosmap_ai_conversations_v1';
  var STORAGE_ACTIVE = 'sosmap_ai_active_conv_v1';
  var STORAGE_SETTINGS = 'sosmap_ai_settings_v1';

  var ALLOWED_IMAGE_EXTS = ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'gif'];
  var ALLOWED_DOC_EXTS = ['pdf', 'txt', 'md', 'docx', 'doc', 'csv', 'json', 'xml', 'yaml', 'yml', 'log'];
  var MAX_IMAGE_SIZE = (typeof AI_CONFIG !== 'undefined' && AI_CONFIG.MAX_IMAGE_SIZE_BYTES) || 10 * 1024 * 1024;
  var MAX_DOC_SIZE = (typeof AI_CONFIG !== 'undefined' && AI_CONFIG.MAX_DOC_SIZE_BYTES) || 20 * 1024 * 1024;

  var QUICK_PROMPTS = [
    {
      icon: '🔥',
      title: 'Thoát nạn khi cháy nhà cao tầng',
      desc: 'Các bước xử lý khói độc, thang bộ và gọi 114 đúng chuẩn PCCC.',
      prompt: 'Hướng dẫn quy trình thoát nạn an toàn khi xảy ra cháy ở chung cư / nhà cao tầng theo chuẩn PCCC.'
    },
    {
      icon: '🏥',
      title: 'Sơ cứu người bị đuối nước',
      desc: 'Cách kiểm tra nhịp thở, CPR và những điều tuyệt đối tránh.',
      prompt: 'Hướng dẫn sơ cứu người bị đuối nước đúng chuẩn Bộ Y tế và Hội Chữ thập đỏ.'
    },
    {
      icon: '🌊',
      title: 'Ứng phó ngập lụt & sạt lở đất',
      desc: 'Nhận biết dấu hiệu lũ quét, ngắt điện và di chuyển an toàn.',
      prompt: 'Kỹ năng ứng phó khi khu vực bị ngập lụt sâu và có nguy cơ sạt lở đất.'
    },
    {
      icon: '🚗',
      title: 'Xử lý hiện trường tai nạn giao thông',
      desc: 'Bảo vệ hiện trường, gọi 113/115 và nguyên tắc không di chuyển nạn nhân.',
      prompt: 'Tôi cần làm gì đầu tiên khi gặp tai nạn giao thông trên đường để đảm bảo an toàn và hỗ trợ nạn nhân?'
    },
    {
      icon: '🎒',
      title: 'Túi đồ khẩn cấp 72 giờ',
      desc: 'Danh mục vật tư thiết yếu gia đình cần chuẩn bị trước bão lũ.',
      prompt: 'Liệt kê danh sách vật dụng thiết yếu trong túi đồ khẩn cấp 72 giờ theo khuyến cáo phòng chống thiên tai.'
    },
    {
      icon: '📷',
      title: 'Phân tích ảnh hiện trường / sự cố',
      desc: 'Kéo thả hoặc dán Ctrl+V ảnh chụp để AI nhận diện nguy cơ.',
      prompt: 'Hãy hướng dẫn cách đánh giá mức độ nguy hiểm từ ảnh hiện trường sự cố và các bước xử lý ban đầu.'
    }
  ];

  var PROMPT_TEMPLATES = [
    { category: 'PCCC & Cứu nạn (114)', title: 'Cháy chập điện gia đình', text: 'Phát hiện cháy do chập điện trong nhà, cần xử lý theo thứ tự nào để không bị điện giật?' },
    { category: 'PCCC & Cứu nạn (114)', title: 'Rò rỉ khí gas', text: 'Ngửi thấy mùi khí gas rò rỉ nồng nặc trong bếp, các bước xử lý an toàn là gì?' },
    { category: 'Sơ cứu Y tế (115)', title: 'Cầm máu vết thương hở', text: 'Hướng dẫn các bước cầm máu tạm thời cho vết thương chảy máu nhiều trong khi chờ xe cấp cứu 115.' },
    { category: 'Sơ cứu Y tế (115)', title: 'Sơ cứu bỏng nhiệt', text: 'Cách sơ cứu ban đầu đúng chuẩn y tế khi bị bỏng nước sôi hoặc bỏng lửa.' },
    { category: 'Thiên tai (112)', title: 'Dấu hiệu sạt lở & lũ quét', text: 'Những dấu hiệu cảnh báo sớm lũ quét và sạt lở đất cần sơ tán ngay lập tức?' },
    { category: 'Điều phối SOSMAP', title: 'Đánh giá sự cố quanh khu vực', text: 'Phân tích bối cảnh bản đồ hiện tại và đề xuất cảnh báo an toàn cho người dân khu vực này.' }
  ];

  var state = {
    conversations: [],
    activeId: '',
    settings: {
      aiProvider: (typeof AI_CONFIG !== 'undefined' && AI_CONFIG.DEFAULT_PROVIDER) || 'backend_rag',
      persona: (typeof AI_CONFIG !== 'undefined' && AI_CONFIG.DEFAULT_PERSONA) || 'emergency_rag',
      backendUrl: (typeof AI_CONFIG !== 'undefined' && AI_CONFIG.BACKEND_RAG_URL) || 'http://localhost:8000',
      geminiApiKey: '',
      geminiModel: (typeof AI_CONFIG !== 'undefined' && AI_CONFIG.DEFAULT_MODEL) || 'gemini-3-flash-preview',
      ollamaBaseUrl: 'http://localhost:11434',
      ollamaModel: 'llama3.1',
      temperature: 0.3,
      maxTokens: 2048
    },
    stagedAttachments: [],
    includeMapContext: false,
    isGenerating: false,
    isListening: false,
    sidebarCollapsed: false,
    convSearchQuery: '',
    inChatSearchQuery: '',
    ragStats: { total: 0, textCount: 0, codeCount: 0, imageCount: 0, status: 'standby' },
    streamInterval: null,
    recognition: null,
    dragCounter: 0
  };

  function el(id) {
    return document.getElementById(id);
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function showAiToast(title, message, type) {
    var stack = el('aiToastStack');
    if (!stack) return;
    var toast = document.createElement('div');
    toast.className = 'sos-ai-toast ' + (type || 'info');
    toast.innerHTML = '<strong>' + escapeHtml(title) + '</strong>' + (message ? '<div style="margin-top:2px;opacity:.85;">' + escapeHtml(message) + '</div>' : '');
    stack.appendChild(toast);
    setTimeout(function () {
      if (toast.parentNode) toast.parentNode.removeChild(toast);
    }, 3600);
  }

  /**
   * Safe Markdown -> HTML formatter (escapes raw HTML first)
   */
  function renderMarkdownSafe(md) {
    var raw = String(md || '');
    var codeBlocks = [];
    // Extract fenced code blocks before escaping
    raw = raw.replace(/```([a-zA-Z0-9_-]*)\n?([\s\S]*?)```/g, function (_, lang, code) {
      var token = '@@CODEBLOCK_' + codeBlocks.length + '@@';
      codeBlocks.push({ lang: lang || 'text', code: code });
      return token;
    });

    var html = escapeHtml(raw);

    // Inline code
    html = html.replace(/`([^`\n]+)`/g, '<code>$1</code>');
    // Bold & italic
    html = html.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\*([^*\n]+)\*/g, '<em>$1</em>');

    var lines = html.split('\n');
    var out = [];
    var inUl = false;
    var inOl = false;

    function closeLists() {
      if (inUl) { out.push('</ul>'); inUl = false; }
      if (inOl) { out.push('</ol>'); inOl = false; }
    }

    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      var trimmed = line.trim();

      if (/^@@CODEBLOCK_(\d+)@@$/.test(trimmed)) {
        closeLists();
        out.push(trimmed);
        continue;
      }
      if (/^###\s+(.+)$/.test(trimmed)) {
        closeLists();
        out.push('<h3>' + trimmed.replace(/^###\s+/, '') + '</h3>');
        continue;
      }
      if (/^##\s+(.+)$/.test(trimmed)) {
        closeLists();
        out.push('<h3>' + trimmed.replace(/^##\s+/, '') + '</h3>');
        continue;
      }
      if (/^#\s+(.+)$/.test(trimmed)) {
        closeLists();
        out.push('<h3>' + trimmed.replace(/^#\s+/, '') + '</h3>');
        continue;
      }
      if (/^&gt;\s?(.*)$/.test(trimmed)) {
        closeLists();
        out.push('<blockquote>' + trimmed.replace(/^&gt;\s?/, '') + '</blockquote>');
        continue;
      }
      if (/^[-*]\s+(.+)$/.test(trimmed)) {
        if (inOl) { out.push('</ol>'); inOl = false; }
        if (!inUl) { out.push('<ul>'); inUl = true; }
        out.push('<li>' + trimmed.replace(/^[-*]\s+/, '') + '</li>');
        continue;
      }
      if (/^\d+\.\s+(.+)$/.test(trimmed)) {
        if (inUl) { out.push('</ul>'); inUl = false; }
        if (!inOl) { out.push('<ol>'); inOl = true; }
        out.push('<li>' + trimmed.replace(/^\d+\.\s+/, '') + '</li>');
        continue;
      }
      if (!trimmed) {
        closeLists();
        continue;
      }
      closeLists();
      out.push('<p>' + line + '</p>');
    }
    closeLists();

    var joined = out.join('\n');
    codeBlocks.forEach(function (blk, idx) {
      var blockHtml =
        '<div class="ai-code-block">' +
        '<div class="ai-code-block-header"><span>' + escapeHtml(blk.lang) + '</span>' +
        '<button type="button" class="ai-icon-btn-xs ai-copy-code-btn" data-code-idx="' + idx + '" style="color:#cbd5e1;">📋 Copy</button></div>' +
        '<pre><code>' + escapeHtml(blk.code) + '</code></pre></div>';
      joined = joined.replace('@@CODEBLOCK_' + idx + '@@', blockHtml);
    });

    return { html: joined, codeBlocks: codeBlocks };
  }

  function loadPersistedState() {
    try {
      var savedConvs = localStorage.getItem(STORAGE_CONVS);
      if (savedConvs) {
        var parsed = JSON.parse(savedConvs);
        if (Array.isArray(parsed) && parsed.length > 0) {
          state.conversations = parsed;
        }
      }
    } catch (e) {}

    if (!state.conversations.length) {
      state.conversations = [{
        id: 'conv-' + Date.now(),
        title: 'Cuộc trò chuyện mới',
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
        isPinned: false,
        messages: []
      }];
    }

    try {
      var savedActive = localStorage.getItem(STORAGE_ACTIVE);
      var exists = state.conversations.some(function (c) { return c.id === savedActive; });
      state.activeId = exists ? savedActive : state.conversations[0].id;
    } catch (e) {
      state.activeId = state.conversations[0].id;
    }

    try {
      var savedSet = localStorage.getItem(STORAGE_SETTINGS);
      if (savedSet) {
        state.settings = Object.assign({}, state.settings, JSON.parse(savedSet));
      }
    } catch (e) {}
  }

  function saveConversations() {
    try {
      // Strip non-serializable rawFile before saving
      var serializable = state.conversations.map(function (c) {
        return {
          id: c.id,
          title: c.title,
          createdAt: c.createdAt,
          updatedAt: c.updatedAt,
          isPinned: !!c.isPinned,
          messages: (c.messages || []).map(function (m) {
            var copy = Object.assign({}, m);
            if (Array.isArray(copy.attachments)) {
              copy.attachments = copy.attachments.map(function (a) {
                return {
                  id: a.id,
                  name: a.name,
                  size: a.size,
                  type: a.type,
                  category: a.category,
                  previewUrl: a.previewUrl && a.previewUrl.length < 300000 ? a.previewUrl : undefined,
                  fileContent: a.fileContent ? a.fileContent.slice(0, 15000) : undefined
                };
              });
            }
            return copy;
          })
        };
      });
      localStorage.setItem(STORAGE_CONVS, JSON.stringify(serializable));
      localStorage.setItem(STORAGE_ACTIVE, state.activeId);
    } catch (e) {}
  }

  function saveSettings() {
    try {
      localStorage.setItem(STORAGE_SETTINGS, JSON.stringify(state.settings));
    } catch (e) {}
  }

  function getActiveConv() {
    return state.conversations.find(function (c) { return c.id === state.activeId; }) || state.conversations[0];
  }

  function createNewConversation() {
    if (state.isGenerating) stopGenerating();
    var id = 'conv-' + Date.now();
    state.conversations.unshift({
      id: id,
      title: 'Cuộc trò chuyện mới',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      isPinned: false,
      messages: []
    });
    state.activeId = id;
    saveConversations();
    renderAll();
    closeMobileSidebar();
  }

  function switchConversation(id) {
    if (state.isGenerating) stopGenerating();
    state.activeId = id;
    saveConversations();
    renderAll();
    closeMobileSidebar();
  }

  function togglePinConversation(id) {
    state.conversations = state.conversations.map(function (c) {
      return c.id === id ? Object.assign({}, c, { isPinned: !c.isPinned }) : c;
    });
    saveConversations();
    renderSidebar();
  }

  function renameConversation(id) {
    var conv = state.conversations.find(function (c) { return c.id === id; });
    if (!conv) return;
    var next = prompt('Nhập tên mới cho cuộc trò chuyện:', conv.title);
    if (next && next.trim()) {
      conv.title = next.trim();
      conv.updatedAt = new Date().toISOString();
      saveConversations();
      renderSidebar();
      renderHeader();
    }
  }

  function deleteConversation(id) {
    if (!confirm('Xóa cuộc trò chuyện này?')) return;
    state.conversations = state.conversations.filter(function (c) { return c.id !== id; });
    if (!state.conversations.length) {
      createNewConversation();
      return;
    }
    if (state.activeId === id) {
      state.activeId = state.conversations[0].id;
    }
    saveConversations();
    renderAll();
  }

  function closeMobileSidebar() {
    var sb = el('aiSidebar');
    if (sb) sb.classList.remove('mobile-open');
  }

  function renderSidebar() {
    var listEl = el('aiConvList');
    if (!listEl) return;
    var q = state.convSearchQuery.trim().toLowerCase();
    var filtered = state.conversations.filter(function (c) {
      if (!q) return true;
      return c.title.toLowerCase().includes(q) ||
        (c.messages || []).some(function (m) { return (m.content || '').toLowerCase().includes(q); });
    });

    var pinned = filtered.filter(function (c) { return c.isPinned; });
    var recent = filtered.filter(function (c) { return !c.isPinned; });

    var html = '';
    function renderGroup(label, items) {
      if (!items.length) return;
      html += '<div class="ai-conv-group-label">' + escapeHtml(label) + '</div>';
      items.forEach(function (c) {
        var activeCls = c.id === state.activeId ? ' active' : '';
        var count = (c.messages || []).length;
        html +=
          '<div class="ai-conv-item' + activeCls + '" data-conv-id="' + escapeHtml(c.id) + '">' +
          '  <div class="ai-conv-meta">' +
          '    <div class="ai-conv-title">' + (c.isPinned ? '📌 ' : '💬 ') + escapeHtml(c.title) + '</div>' +
          '    <div class="ai-conv-sub">' + count + ' tin nhắn</div>' +
          '  </div>' +
          '  <div class="ai-conv-actions">' +
          '    <button type="button" class="ai-icon-btn-xs" data-act="pin" data-id="' + escapeHtml(c.id) + '" title="Ghim">📌</button>' +
          '    <button type="button" class="ai-icon-btn-xs" data-act="rename" data-id="' + escapeHtml(c.id) + '" title="Đổi tên">✏️</button>' +
          '    <button type="button" class="ai-icon-btn-xs" data-act="delete" data-id="' + escapeHtml(c.id) + '" title="Xóa">🗑️</button>' +
          '  </div>' +
          '</div>';
      });
    }

    renderGroup('Đã ghim', pinned);
    renderGroup('Gần đây', recent);

    if (!html) {
      html = '<div style="padding:16px;text-align:center;font-size:12px;color:var(--ai-text-muted);">Không tìm thấy cuộc trò chuyện phù hợp.</div>';
    }
    listEl.innerHTML = html;
  }

  function renderHeader() {
    var conv = getActiveConv();
    var titleEl = el('aiHeaderTitle');
    if (titleEl && conv) titleEl.textContent = conv.title;

    var personaSel = el('aiPersonaSelect');
    if (personaSel) personaSel.value = state.settings.persona || 'emergency_rag';

    var kbBadge = el('aiKbCountLabel');
    if (kbBadge) {
      kbBadge.textContent = state.ragStats.total > 0
        ? state.ragStats.total.toLocaleString() + ' chunks RAG'
        : 'Kho tri thức chính thống';
    }
  }

  function renderMessages() {
    var container = el('aiMessagesInner');
    var scroller = el('aiMessagesContainer');
    if (!container || !scroller) return;

    var conv = getActiveConv();
    var msgs = (conv && conv.messages) || [];
    var searchQ = state.inChatSearchQuery.trim().toLowerCase();
    if (searchQ) {
      msgs = msgs.filter(function (m) { return (m.content || '').toLowerCase().includes(searchQ); });
    }

    if (!msgs.length && !searchQ) {
      var cardsHtml = QUICK_PROMPTS.map(function (p, i) {
        return (
          '<div class="ai-quick-card" data-quick-idx="' + i + '">' +
          '  <div class="ai-quick-card-title"><span>' + p.icon + '</span><span>' + escapeHtml(p.title) + '</span></div>' +
          '  <div class="ai-quick-card-desc">' + escapeHtml(p.desc) + '</div>' +
          '</div>'
        );
      }).join('');

      container.innerHTML =
        '<div class="ai-welcome">' +
        '  <div class="ai-welcome-badge">🛡️ Multimodal RAG • Tài liệu Chính thống</div>' +
        '  <h2>Trợ lý Khẩn cấp & Cứu hộ SOSMAP AI</h2>' +
        '  <p>Hỗ trợ tra cứu quy trình ứng phó thiên tai, PCCC, sơ cấp cứu theo tài liệu chính thống; nhận diện ảnh chụp hiện trường (OCR/Vision) và phân tích báo cáo đính kèm.</p>' +
        '  <div class="ai-quick-grid">' + cardsHtml + '</div>' +
        '</div>';
      return;
    }

    if (!msgs.length && searchQ) {
      container.innerHTML = '<div style="text-align:center;padding:30px;color:var(--ai-text-muted);">Không tìm thấy tin nhắn khớp từ khóa "' + escapeHtml(searchQ) + '".</div>';
      return;
    }

    var lastAiId = '';
    for (var k = msgs.length - 1; k >= 0; k--) {
      if (msgs[k].role === 'assistant') { lastAiId = msgs[k].id; break; }
    }

    var codeBlockRegistry = {};
    var htmlParts = msgs.map(function (m) {
      var isUser = m.role === 'user';
      var timeStr = '';
      try {
        timeStr = new Date(m.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      } catch (e) {}

      var attHtml = '';
      if (Array.isArray(m.attachments) && m.attachments.length > 0) {
        attHtml = '<div class="ai-attachments-row">' + m.attachments.map(function (a, aIdx) {
          var thumb = a.category === 'image' && a.previewUrl
            ? '<img src="' + escapeHtml(a.previewUrl) + '" alt="' + escapeHtml(a.name) + '">'
            : '<span>📄</span>';
          return '<div class="ai-att-chip" data-msg-id="' + escapeHtml(m.id) + '" data-att-idx="' + aIdx + '">' +
            thumb + '<span class="ai-att-chip-name">' + escapeHtml(a.name) + '</span></div>';
        }).join('') + '</div>';
      }

      var bubbleHtml = '';
      if (isUser) {
        bubbleHtml = '<div class="ai-bubble">' + escapeHtml(m.content).replace(/\n/g, '<br>') + '</div>';
      } else {
        var rendered = renderMarkdownSafe(m.content || '');
        rendered.codeBlocks.forEach(function (cb, idx) {
          codeBlockRegistry[m.id + ':' + idx] = cb.code;
        });
        var cursor = m.isStreaming ? '<span class="ai-streaming-cursor"></span>' : '';
        bubbleHtml = '<div class="ai-bubble" data-msg-code-owner="' + escapeHtml(m.id) + '">' + rendered.html + cursor + '</div>';
      }

      var sourcesHtml = '';
      if (!isUser && Array.isArray(m.sources) && m.sources.length > 0 && !m.isStreaming) {
        var backendBase = String((state.settings && state.settings.backendUrl) || 'http://localhost:8000').replace(/\/+$/, '');
        sourcesHtml =
          '<div class="ai-sources-box">' +
          '  <div class="ai-sources-title">📚 Nguồn Tài liệu Chính thống (' + m.sources.length + ' trích dẫn)</div>' +
          m.sources.map(function (s, sIdx) {
            var scorePct = s.similarity_score ? Math.round(Number(s.similarity_score) * 100) + '% khớp' : 'Chính thống';
            var mediaHtml = '';
            if (s.image_url) {
              var rawImgUrl = String(s.image_url).trim();
              var fullImgUrl = /^https?:\/\//i.test(rawImgUrl)
                ? rawImgUrl
                : backendBase + (rawImgUrl.charAt(0) === '/' ? '' : '/') + rawImgUrl;
              var capText = s.caption || s.section || 'Minh họa từ tài liệu chính thống';
              mediaHtml =
                '<div class="ai-source-media">' +
                '  <a href="' + escapeHtml(fullImgUrl) + '" target="_blank" rel="noopener noreferrer">' +
                '    <img src="' + escapeHtml(fullImgUrl) + '" alt="' + escapeHtml(capText) + '" loading="lazy">' +
                '  </a>' +
                '  <div class="ai-source-caption">🖼️ ' + escapeHtml(capText) + '</div>' +
                '</div>';
            }
            return (
              '<div class="ai-source-card' + (sIdx === 0 ? ' expanded' : '') + '">' +
              '  <div class="ai-source-head">' +
              '    <span>' + (s.image_url ? '🖼️ ' : '📖 ') + escapeHtml(s.source || 'Tài liệu chuẩn') + (s.section ? ' — ' + escapeHtml(s.section) : '') + '</span>' +
              '    <span class="ai-source-score">' + escapeHtml(scorePct) + '</span>' +
              '  </div>' +
              '  <div class="ai-source-excerpt">' +
              escapeHtml((s.content || '').slice(0, 420)) +
              mediaHtml +
              '  </div>' +
              '</div>'
            );
          }).join('') +
          '</div>';
      }

      var followHtml = '';
      if (!isUser && m.id === lastAiId && Array.isArray(m.suggestedFollowUps) && m.suggestedFollowUps.length > 0 && !m.isStreaming) {
        followHtml = '<div class="ai-followups">' +
          m.suggestedFollowUps.map(function (fq) {
            return '<button type="button" class="ai-followup-chip" data-followup="' + escapeHtml(fq) + '">↪ ' + escapeHtml(fq) + '</button>';
          }).join('') + '</div>';
      }

      var actionsHtml = '<div class="ai-msg-actions">';
      actionsHtml += '<button type="button" class="ai-action-btn" data-msg-act="copy" data-id="' + escapeHtml(m.id) + '" title="Sao chép">📋</button>';
      if (!isUser && !m.isStreaming) {
        actionsHtml += '<button type="button" class="ai-action-btn" data-msg-act="speak" data-id="' + escapeHtml(m.id) + '" title="Đọc tiếng Việt">🔊</button>';
        actionsHtml += '<button type="button" class="ai-action-btn' + (m.reaction === 'like' ? ' active' : '') + '" data-msg-act="like" data-id="' + escapeHtml(m.id) + '" title="Hữu ích">👍</button>';
        actionsHtml += '<button type="button" class="ai-action-btn' + (m.reaction === 'dislike' ? ' active' : '') + '" data-msg-act="dislike" data-id="' + escapeHtml(m.id) + '" title="Chưa ổn">👎</button>';
        if (m.id === lastAiId) {
          actionsHtml += '<button type="button" class="ai-action-btn" data-msg-act="regen" data-id="' + escapeHtml(m.id) + '" title="Tạo lại">🔄 Tạo lại</button>';
        }
      } else if (isUser && !state.isGenerating) {
        actionsHtml += '<button type="button" class="ai-action-btn" data-msg-act="edit" data-id="' + escapeHtml(m.id) + '" title="Sửa câu hỏi">✏️</button>';
      }
      actionsHtml += '<button type="button" class="ai-action-btn" data-msg-act="delete" data-id="' + escapeHtml(m.id) + '" title="Xóa">🗑️</button>';
      actionsHtml += '</div>';

      return (
        '<div class="ai-msg-row ' + (isUser ? 'user' : 'assistant') + '">' +
        '  <div class="ai-avatar ' + (isUser ? 'user' : 'assistant') + '">' + (isUser ? '👤' : '🤖') + '</div>' +
        '  <div class="ai-msg-body">' +
        '    <div class="ai-msg-header">' +
        '      <span>' + (isUser ? 'Bạn' : 'SOSMAP AI') + '</span>' +
        (m.modelUsed ? '<span class="ai-model-badge">' + escapeHtml(m.modelUsed) + '</span>' : '') +
        (timeStr ? '<span>' + escapeHtml(timeStr) + '</span>' : '') +
        '    </div>' +
        attHtml +
        bubbleHtml +
        sourcesHtml +
        followHtml +
        actionsHtml +
        '  </div>' +
        '</div>'
      );
    });

    container.innerHTML = htmlParts.join('');
    container._codeBlockRegistry = codeBlockRegistry;
    scroller.scrollTop = scroller.scrollHeight;
  }

  function renderStagedAttachments() {
    var box = el('aiStagedAttachments');
    if (!box) return;
    if (!state.stagedAttachments.length) {
      box.style.display = 'none';
      box.innerHTML = '';
      return;
    }
    box.style.display = 'flex';
    box.innerHTML = state.stagedAttachments.map(function (a, idx) {
      var thumb = a.category === 'image' && a.previewUrl
        ? '<img src="' + escapeHtml(a.previewUrl) + '" alt="' + escapeHtml(a.name) + '">'
        : '<span>📄</span>';
      return (
        '<div class="ai-att-chip" data-staged-idx="' + idx + '">' +
        thumb +
        '<span class="ai-att-chip-name">' + escapeHtml(a.name) + '</span>' +
        '<button type="button" class="ai-att-remove" data-remove-staged="' + idx + '" title="Gỡ">×</button>' +
        '</div>'
      );
    }).join('');
  }

  function renderComposerState() {
    var sendBtn = el('aiSendBtn');
    var inputEl = el('aiPromptInput');
    if (sendBtn) {
      if (state.isGenerating) {
        sendBtn.className = 'ai-send-btn stop';
        sendBtn.innerHTML = '⏹ Dừng';
        sendBtn.disabled = false;
      } else {
        sendBtn.className = 'ai-send-btn';
        sendBtn.innerHTML = 'Gửi ➤';
        var hasText = inputEl && inputEl.value.trim().length > 0;
        sendBtn.disabled = !(hasText || state.stagedAttachments.length > 0);
      }
    }
    var ctxBtn = el('aiMapContextToggle');
    if (ctxBtn) {
      ctxBtn.classList.toggle('active', state.includeMapContext);
      ctxBtn.textContent = state.includeMapContext ? '📍 Đã bật ngữ cảnh Bản đồ' : '📍 Kèm ngữ cảnh Bản đồ';
    }
  }

  function renderAll() {
    renderSidebar();
    renderHeader();
    renderMessages();
    renderStagedAttachments();
    renderComposerState();
  }

  /**
   * Validate & attach files (images + official documents)
   */
  function processFiles(fileList) {
    var files = Array.from(fileList || []);
    var errors = [];

    files.forEach(function (file) {
      var ext = file.name.indexOf('.') !== -1 ? file.name.split('.').pop().toLowerCase() : '';
      var isImage = ALLOWED_IMAGE_EXTS.indexOf(ext) !== -1 || (file.type && file.type.indexOf('image/') === 0);
      var isDoc = ALLOWED_DOC_EXTS.indexOf(ext) !== -1;

      if (!isImage && !isDoc) {
        errors.push(file.name + ': Định dạng .' + (ext || '?') + ' chưa hỗ trợ.');
        return;
      }
      if (isImage && file.size > MAX_IMAGE_SIZE) {
        errors.push(file.name + ': Ảnh vượt quá 10 MB.');
        return;
      }
      if (isDoc && file.size > MAX_DOC_SIZE) {
        errors.push(file.name + ': Tài liệu vượt quá 20 MB.');
        return;
      }

      var att = {
        id: 'att-' + Date.now() + '-' + Math.random().toString(36).slice(2, 7),
        name: file.name,
        size: file.size,
        type: file.type || 'application/octet-stream',
        category: isImage ? 'image' : 'document',
        rawFile: file
      };

      var reader = new FileReader();
      if (isImage) {
        reader.onload = function (ev) {
          att.previewUrl = ev.target.result;
          state.stagedAttachments.push(att);
          renderStagedAttachments();
          renderComposerState();
        };
        reader.readAsDataURL(file);
      } else if (['txt', 'md', 'csv', 'json', 'xml', 'yaml', 'yml', 'log'].indexOf(ext) !== -1) {
        reader.onload = function (ev) {
          att.fileContent = String(ev.target.result || '').slice(0, 30000);
          state.stagedAttachments.push(att);
          renderStagedAttachments();
          renderComposerState();
        };
        reader.readAsText(file);
      } else {
        state.stagedAttachments.push(att);
        renderStagedAttachments();
        renderComposerState();
      }
    });

    var errBox = el('aiValidationAlert');
    if (errBox) {
      if (errors.length) {
        errBox.style.display = 'flex';
        errBox.innerHTML = '<span>⚠️ ' + escapeHtml(errors.join(' | ')) + '</span><button type="button" class="ai-icon-btn-xs" id="aiDismissErr">✕</button>';
      } else {
        errBox.style.display = 'none';
      }
    }
  }

  function stopGenerating() {
    if (state.streamInterval) {
      clearInterval(state.streamInterval);
      state.streamInterval = null;
    }
    var conv = getActiveConv();
    if (conv && Array.isArray(conv.messages)) {
      conv.messages = conv.messages.map(function (m) {
        return m.isStreaming ? Object.assign({}, m, { isStreaming: false }) : m;
      });
    }
    state.isGenerating = false;
    saveConversations();
    renderMessages();
    renderComposerState();
  }

  function streamAssistantReply(aiRes) {
    var conv = getActiveConv();
    if (!conv) return;
    var aiId = 'msg-ai-' + Date.now();
    var fullText = aiRes.content || '';

    conv.messages.push({
      id: aiId,
      role: 'assistant',
      content: '',
      timestamp: new Date().toISOString(),
      isStreaming: true,
      sources: aiRes.sources || [],
      suggestedFollowUps: aiRes.followUps || [],
      modelUsed: aiRes.modelBadge || 'SOSMAP AI'
    });
    conv.updatedAt = new Date().toISOString();
    renderMessages();

    var idx = 0;
    var chunk = 8;
    if (state.streamInterval) clearInterval(state.streamInterval);
    state.streamInterval = setInterval(function () {
      idx += chunk;
      var done = idx >= fullText.length;
      var sliced = fullText.slice(0, idx);
      conv.messages = conv.messages.map(function (m) {
        return m.id === aiId ? Object.assign({}, m, { content: sliced, isStreaming: !done }) : m;
      });
      renderMessages();

      if (done) {
        clearInterval(state.streamInterval);
        state.streamInterval = null;
        state.isGenerating = false;
        saveConversations();
        renderComposerState();
      }
    }, 15);
  }

  async function sendMessage(overrideText, overrideAttachments) {
    if (state.isGenerating) return;
    var inputEl = el('aiPromptInput');
    var text = typeof overrideText === 'string' ? overrideText : (inputEl ? inputEl.value : '');
    var attachments = Array.isArray(overrideAttachments) ? overrideAttachments : state.stagedAttachments.slice();

    if (!text.trim() && !attachments.length) return;

    var conv = getActiveConv();
    if (!conv) return;

    if (conv.messages.length === 0 && conv.title === 'Cuộc trò chuyện mới') {
      conv.title = text.trim()
        ? text.trim().slice(0, 42) + (text.trim().length > 42 ? '...' : '')
        : 'Đính kèm: ' + attachments[0].name;
    }

    conv.messages.push({
      id: 'msg-user-' + Date.now(),
      role: 'user',
      content: text.trim(),
      attachments: attachments.length ? attachments : undefined,
      timestamp: new Date().toISOString()
    });
    conv.updatedAt = new Date().toISOString();

    if (typeof overrideText !== 'string' && inputEl) {
      inputEl.value = '';
      inputEl.style.height = 'auto';
    }
    if (!Array.isArray(overrideAttachments)) {
      state.stagedAttachments = [];
      renderStagedAttachments();
    }

    state.isGenerating = true;
    saveConversations();
    renderSidebar();
    renderHeader();
    renderMessages();
    renderComposerState();

    try {
      var res = await global.SOSMAP_AI_ENGINE.generateAssistantResponse(
        text,
        attachments,
        state.settings,
        { includeMapContext: state.includeMapContext }
      );
      streamAssistantReply(res);
    } catch (err) {
      state.isGenerating = false;
      renderComposerState();
      showAiToast('Lỗi phản hồi AI', err && err.message ? err.message : 'Không thể xử lý yêu cầu.', 'error');
    }
  }

  function toggleVoiceInput() {
    var SpeechRec = global.SpeechRecognition || global.webkitSpeechRecognition;
    if (!SpeechRec) {
      showAiToast('Không hỗ trợ Micro', 'Trình duyệt chưa hỗ trợ Web Speech API (khuyên dùng Chrome/Edge).', 'error');
      return;
    }
    var micBtn = el('aiMicBtn');
    if (state.isListening && state.recognition) {
      try { state.recognition.stop(); } catch (e) {}
      state.isListening = false;
      if (micBtn) micBtn.classList.remove('recording');
      return;
    }

    var rec = new SpeechRec();
    rec.lang = 'vi-VN';
    rec.continuous = false;
    rec.interimResults = false;
    rec.onstart = function () {
      state.isListening = true;
      if (micBtn) micBtn.classList.add('recording');
    };
    rec.onresult = function (e) {
      var transcript = '';
      for (var i = e.resultIndex; i < e.results.length; i++) {
        transcript += e.results[i][0].transcript;
      }
      var inputEl = el('aiPromptInput');
      if (inputEl && transcript.trim()) {
        inputEl.value = (inputEl.value ? inputEl.value + ' ' : '') + transcript.trim();
        renderComposerState();
      }
    };
    rec.onerror = function () {
      state.isListening = false;
      if (micBtn) micBtn.classList.remove('recording');
    };
    rec.onend = function () {
      state.isListening = false;
      if (micBtn) micBtn.classList.remove('recording');
    };
    state.recognition = rec;
    rec.start();
  }

  function speakText(text) {
    if (!('speechSynthesis' in global)) {
      showAiToast('Không hỗ trợ TTS', 'Trình duyệt không hỗ trợ đọc văn bản.', 'error');
      return;
    }
    global.speechSynthesis.cancel();
    var clean = String(text || '').replace(/```[\s\S]*?```/g, 'Đoạn nội dung kỹ thuật.').replace(/[*_#`>]/g, '').replace(/\n+/g, ' ');
    var utt = new SpeechSynthesisUtterance(clean);
    utt.lang = 'vi-VN';
    utt.rate = 1.02;
    global.speechSynthesis.speak(utt);
  }

  function openModal(id) {
    var m = el(id);
    if (m) m.classList.add('open');
  }

  function closeModal(id) {
    var m = el(id);
    if (m) m.classList.remove('open');
  }

  function refreshKnowledgeStats() {
    if (!global.SOSMAP_AI_ENGINE) return;
    global.SOSMAP_AI_ENGINE.fetchKnowledgeStats(state.settings.backendUrl)
      .then(function (data) {
        state.ragStats = {
          total: data.total_records || 0,
          textCount: (data.collections && data.collections.qwen3_text) || 0,
          codeCount: (data.collections && (data.collections.e5_protocols || data.collections.jina_code)) || 0,
          imageCount: data.total_images || (data.collections && data.collections.book_images) || 0,
          status: data.status || 'ready'
        };
        renderHeader();
        if (el('aiStatTotal')) el('aiStatTotal').textContent = state.ragStats.total.toLocaleString();
        if (el('aiStatText')) el('aiStatText').textContent = state.ragStats.textCount.toLocaleString();
        if (el('aiStatCode')) el('aiStatCode').textContent = state.ragStats.codeCount.toLocaleString();
        if (el('aiStatImages')) el('aiStatImages').textContent = state.ragStats.imageCount.toLocaleString();
      })
      .catch(function () {});
  }

  function populateSettingsModal() {
    if (el('aiSetProvider')) el('aiSetProvider').value = state.settings.aiProvider;
    if (el('aiSetBackendUrl')) el('aiSetBackendUrl').value = state.settings.backendUrl || '';
    if (el('aiSetGeminiKey')) el('aiSetGeminiKey').value = state.settings.geminiApiKey || '';
    if (el('aiSetGeminiModel')) el('aiSetGeminiModel').value = state.settings.geminiModel || 'gemini-3-flash-preview';
    if (el('aiSetOllamaUrl')) el('aiSetOllamaUrl').value = state.settings.ollamaBaseUrl || 'http://localhost:11434';
    if (el('aiSetTemp')) el('aiSetTemp').value = String(state.settings.temperature);
    if (el('aiSetTempVal')) el('aiSetTempVal').textContent = String(state.settings.temperature);
    if (el('aiSetMaxTokens')) el('aiSetMaxTokens').value = String(state.settings.maxTokens);
  }

  function renderPromptTemplatesModal() {
    var body = el('aiTemplatesBody');
    if (!body) return;
    body.innerHTML = PROMPT_TEMPLATES.map(function (t, i) {
      return (
        '<div class="ai-quick-card" data-tpl-idx="' + i + '" style="margin-bottom:8px;">' +
        '  <div style="font-size:11px;font-weight:700;color:var(--ai-primary);">' + escapeHtml(t.category) + '</div>' +
        '  <div class="ai-quick-card-title" style="margin-top:3px;">' + escapeHtml(t.title) + '</div>' +
        '  <div class="ai-quick-card-desc">' + escapeHtml(t.text) + '</div>' +
        '</div>'
      );
    }).join('');
  }

  function navigateToAiSection() {
    var aiNav = document.querySelector('.navbar-nav .nav-link[data-section="ai-assistant"]');
    if (aiNav) {
      aiNav.click();
    } else {
      document.querySelectorAll('.content-section').forEach(function (sec) {
        sec.classList.remove('active');
        sec.style.display = 'none';
      });
      var aiSec = el('ai-section');
      if (aiSec) {
        aiSec.classList.add('active');
        aiSec.style.display = 'flex';
      }
    }
    onActivate();
  }

  function navigateBackToMap() {
    var mapNav = document.querySelector('.navbar-nav .nav-link[data-section="map"]') ||
      document.querySelector('.navbar-nav .nav-link[data-section="home"]');
    if (mapNav) mapNav.click();
  }

  function onActivate() {
    renderAll();
    refreshKnowledgeStats();
    setTimeout(function () {
      var inp = el('aiPromptInput');
      if (inp) inp.focus();
    }, 80);
  }

  function bindEvents() {
    var floatingBtn = el('aiFloatingBtn');
    if (floatingBtn) {
      floatingBtn.addEventListener('click', navigateToAiSection);
    }

    var backMapBtn = el('aiBackToMapBtn');
    if (backMapBtn) {
      backMapBtn.addEventListener('click', navigateBackToMap);
    }

    var toggleSbBtn = el('aiToggleSidebarBtn');
    if (toggleSbBtn) {
      toggleSbBtn.addEventListener('click', function () {
        var sb = el('aiSidebar');
        if (!sb) return;
        if (window.innerWidth <= 900) {
          sb.classList.toggle('mobile-open');
        } else {
          state.sidebarCollapsed = !state.sidebarCollapsed;
          sb.classList.toggle('collapsed', state.sidebarCollapsed);
        }
      });
    }

    var newChatBtn = el('aiNewChatBtn');
    if (newChatBtn) newChatBtn.addEventListener('click', createNewConversation);

    var convSearch = el('aiConvSearchInput');
    if (convSearch) {
      convSearch.addEventListener('input', function () {
        state.convSearchQuery = this.value;
        renderSidebar();
      });
    }

    var convList = el('aiConvList');
    if (convList) {
      convList.addEventListener('click', function (e) {
        var actBtn = e.target.closest('[data-act]');
        if (actBtn) {
          e.stopPropagation();
          var act = actBtn.getAttribute('data-act');
          var id = actBtn.getAttribute('data-id');
          if (act === 'pin') togglePinConversation(id);
          if (act === 'rename') renameConversation(id);
          if (act === 'delete') deleteConversation(id);
          return;
        }
        var item = e.target.closest('[data-conv-id]');
        if (item) {
          switchConversation(item.getAttribute('data-conv-id'));
        }
      });
    }

    var personaSel = el('aiPersonaSelect');
    if (personaSel) {
      personaSel.addEventListener('change', function () {
        state.settings.persona = this.value;
        saveSettings();
        showAiToast('Đã đổi vai trò AI', this.options[this.selectedIndex].text, 'info');
      });
    }

    var inChatSearchToggle = el('aiSearchChatBtn');
    if (inChatSearchToggle) {
      inChatSearchToggle.addEventListener('click', function () {
        var bar = el('aiInChatSearchBar');
        if (!bar) return;
        bar.classList.toggle('open');
        if (bar.classList.contains('open') && el('aiInChatSearchInput')) {
          el('aiInChatSearchInput').focus();
        } else {
          state.inChatSearchQuery = '';
          renderMessages();
        }
      });
    }

    var inChatSearchInput = el('aiInChatSearchInput');
    if (inChatSearchInput) {
      inChatSearchInput.addEventListener('input', function () {
        state.inChatSearchQuery = this.value;
        renderMessages();
      });
    }

    var ctxBtn = el('aiMapContextToggle');
    if (ctxBtn) {
      ctxBtn.addEventListener('click', function () {
        state.includeMapContext = !state.includeMapContext;
        renderComposerState();
      });
    }

    var promptInput = el('aiPromptInput');
    if (promptInput) {
      promptInput.addEventListener('input', function () {
        this.style.height = 'auto';
        this.style.height = Math.min(this.scrollHeight, 160) + 'px';
        renderComposerState();
      });
      promptInput.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          sendMessage();
        }
      });
      promptInput.addEventListener('paste', function (e) {
        var items = e.clipboardData && e.clipboardData.items;
        if (!items) return;
        var pastedFiles = [];
        for (var i = 0; i < items.length; i++) {
          if (items[i].kind === 'file') {
            var f = items[i].getAsFile();
            if (f) pastedFiles.push(f);
          }
        }
        if (pastedFiles.length) {
          e.preventDefault();
          processFiles(pastedFiles);
          showAiToast('Đã dán tệp từ Clipboard', pastedFiles.length + ' tệp đính kèm', 'info');
        }
      });
    }

    var sendBtn = el('aiSendBtn');
    if (sendBtn) {
      sendBtn.addEventListener('click', function () {
        if (state.isGenerating) stopGenerating();
        else sendMessage();
      });
    }

    var attachBtn = el('aiAttachBtn');
    var fileInput = el('aiFileInput');
    if (attachBtn && fileInput) {
      attachBtn.addEventListener('click', function () { fileInput.click(); });
      fileInput.addEventListener('change', function () {
        if (this.files && this.files.length) processFiles(this.files);
        this.value = '';
      });
    }

    var micBtn = el('aiMicBtn');
    if (micBtn) micBtn.addEventListener('click', toggleVoiceInput);

    // Quick pills in composer
    document.addEventListener('click', function (e) {
      var pill = e.target.closest('[data-quick-pill]');
      if (pill) {
        var txt = pill.getAttribute('data-quick-pill');
        var inp = el('aiPromptInput');
        if (inp) {
          inp.value = txt;
          inp.focus();
          renderComposerState();
        }
      }
      var dismissErr = e.target.closest('#aiDismissErr');
      if (dismissErr && el('aiValidationAlert')) {
        el('aiValidationAlert').style.display = 'none';
      }
    });

    // Staged attachments remove / preview
    var stagedBox = el('aiStagedAttachments');
    if (stagedBox) {
      stagedBox.addEventListener('click', function (e) {
        var rm = e.target.closest('[data-remove-staged]');
        if (rm) {
          var idx = Number(rm.getAttribute('data-remove-staged'));
          state.stagedAttachments.splice(idx, 1);
          renderStagedAttachments();
          renderComposerState();
          return;
        }
        var chip = e.target.closest('[data-staged-idx]');
        if (chip) {
          var att = state.stagedAttachments[Number(chip.getAttribute('data-staged-idx'))];
          if (att) previewAttachment(att);
        }
      });
    }

    // Message container interactions
    var msgsInner = el('aiMessagesInner');
    if (msgsInner) {
      msgsInner.addEventListener('click', function (e) {
        var quickCard = e.target.closest('[data-quick-idx]');
        if (quickCard) {
          var qp = QUICK_PROMPTS[Number(quickCard.getAttribute('data-quick-idx'))];
          if (qp) sendMessage(qp.prompt, []);
          return;
        }

        var followBtn = e.target.closest('[data-followup]');
        if (followBtn) {
          sendMessage(followBtn.getAttribute('data-followup'), []);
          return;
        }

        var sourceHead = e.target.closest('.ai-source-head');
        if (sourceHead) {
          var card = sourceHead.closest('.ai-source-card');
          if (card) card.classList.toggle('expanded');
          return;
        }

        var copyCodeBtn = e.target.closest('.ai-copy-code-btn');
        if (copyCodeBtn) {
          var owner = copyCodeBtn.closest('[data-msg-code-owner]');
          var codeIdx = copyCodeBtn.getAttribute('data-code-idx');
          if (owner && msgsInner._codeBlockRegistry) {
            var code = msgsInner._codeBlockRegistry[owner.getAttribute('data-msg-code-owner') + ':' + codeIdx];
            if (code) {
              navigator.clipboard.writeText(code);
              showAiToast('Đã sao chép đoạn mã', '', 'success');
            }
          }
          return;
        }

        var attChip = e.target.closest('[data-msg-id][data-att-idx]');
        if (attChip) {
          var conv = getActiveConv();
          var m = conv && conv.messages.find(function (x) { return x.id === attChip.getAttribute('data-msg-id'); });
          var att = m && m.attachments && m.attachments[Number(attChip.getAttribute('data-att-idx'))];
          if (att) previewAttachment(att);
          return;
        }

        var actBtn = e.target.closest('[data-msg-act]');
        if (actBtn) {
          handleMessageAction(actBtn.getAttribute('data-msg-act'), actBtn.getAttribute('data-id'));
        }
      });
    }

    // Drag & Drop across AI main panel
    var aiMain = el('aiMainPanel');
    var dropOverlay = el('aiDropOverlay');
    if (aiMain && dropOverlay) {
      aiMain.addEventListener('dragenter', function (e) {
        if (e.dataTransfer && Array.from(e.dataTransfer.types || []).indexOf('Files') !== -1) {
          e.preventDefault();
          state.dragCounter++;
          dropOverlay.classList.add('active');
        }
      });
      aiMain.addEventListener('dragover', function (e) {
        if (e.dataTransfer && Array.from(e.dataTransfer.types || []).indexOf('Files') !== -1) {
          e.preventDefault();
        }
      });
      aiMain.addEventListener('dragleave', function (e) {
        if (e.dataTransfer && Array.from(e.dataTransfer.types || []).indexOf('Files') !== -1) {
          state.dragCounter = Math.max(0, state.dragCounter - 1);
          if (state.dragCounter === 0) dropOverlay.classList.remove('active');
        }
      });
      aiMain.addEventListener('drop', function (e) {
        state.dragCounter = 0;
        dropOverlay.classList.remove('active');
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
          e.preventDefault();
          processFiles(e.dataTransfer.files);
          showAiToast('Đã đính kèm tệp', e.dataTransfer.files.length + ' tệp sẵn sàng phân tích', 'info');
        }
      });
    }

    // Modals wiring
    var openSetBtn = el('aiSettingsBtn');
    if (openSetBtn) openSetBtn.addEventListener('click', function () { populateSettingsModal(); openModal('aiSettingsModal'); });

    var saveSetBtn = el('aiSaveSettingsBtn');
    if (saveSetBtn) {
      saveSetBtn.addEventListener('click', function () {
        state.settings.aiProvider = el('aiSetProvider').value;
        state.settings.backendUrl = el('aiSetBackendUrl').value.trim() || 'http://localhost:8000';
        state.settings.geminiApiKey = el('aiSetGeminiKey').value.trim();
        state.settings.geminiModel = el('aiSetGeminiModel').value.trim() || 'gemini-3-flash-preview';
        state.settings.ollamaBaseUrl = el('aiSetOllamaUrl').value.trim() || 'http://localhost:11434';
        state.settings.temperature = parseFloat(el('aiSetTemp').value) || 0.3;
        state.settings.maxTokens = parseInt(el('aiSetMaxTokens').value, 10) || 2048;
        saveSettings();
        closeModal('aiSettingsModal');
        refreshKnowledgeStats();
        showAiToast('Đã lưu cài đặt AI', 'Nhà cung cấp: ' + state.settings.aiProvider, 'success');
      });
    }

    var tempSlider = el('aiSetTemp');
    if (tempSlider && el('aiSetTempVal')) {
      tempSlider.addEventListener('input', function () {
        el('aiSetTempVal').textContent = this.value;
      });
    }

    var openKnowBtn = el('aiKnowledgeBtn');
    var openKnowBtn2 = el('aiSidebarKnowledgeBtn');
    [openKnowBtn, openKnowBtn2].forEach(function (btn) {
      if (btn) btn.addEventListener('click', function () { refreshKnowledgeStats(); openModal('aiKnowledgeModal'); });
    });

    var kbZone = el('aiKbDropzone');
    var kbFileInput = el('aiKbFileInput');
    if (kbZone && kbFileInput) {
      kbZone.addEventListener('click', function () { kbFileInput.click(); });
      kbFileInput.addEventListener('change', function () {
        if (this.files && this.files[0]) {
          el('aiKbSelectedName').textContent = this.files[0].name + ' (' + (this.files[0].size / 1024).toFixed(1) + ' KB)';
        }
      });
    }

    var kbUploadBtn = el('aiKbUploadBtn');
    if (kbUploadBtn && kbFileInput) {
      kbUploadBtn.addEventListener('click', async function () {
        var f = kbFileInput.files && kbFileInput.files[0];
        if (!f) { showAiToast('Chưa chọn tệp', 'Vui lòng chọn tài liệu PDF/TXT/MD/DOCX.', 'error'); return; }
        kbUploadBtn.disabled = true;
        kbUploadBtn.textContent = 'Đang nạp vào RAG...';
        try {
          var res = await global.SOSMAP_AI_ENGINE.uploadKnowledgeDocument(f, {
            language: el('aiKbLang').value,
            topic: el('aiKbTopic').value.trim() || 'Tài liệu khẩn cấp chính thống'
          }, state.settings.backendUrl);
          el('aiKbResult').style.display = 'block';
          el('aiKbResult').textContent = '✅ ' + (res.message || 'Nạp tài liệu thành công!') + (res.chunks_created ? ' (' + res.chunks_created + ' chunks)' : '');
          refreshKnowledgeStats();
          showAiToast('Nạp tài liệu thành công', f.name, 'success');
        } catch (err) {
          el('aiKbResult').style.display = 'block';
          el('aiKbResult').textContent = '⚠️ ' + (err.message || 'Backend RAG chưa chạy hoặc chưa cấu hình.');
        } finally {
          kbUploadBtn.disabled = false;
          kbUploadBtn.textContent = 'Nạp vào Kho Tri thức RAG';
        }
      });
    }

    var openTplBtn = el('aiTemplatesBtn');
    if (openTplBtn) {
      openTplBtn.addEventListener('click', function () {
        renderPromptTemplatesModal();
        openModal('aiTemplatesModal');
      });
    }
    var tplBody = el('aiTemplatesBody');
    if (tplBody) {
      tplBody.addEventListener('click', function (e) {
        var card = e.target.closest('[data-tpl-idx]');
        if (card) {
          var tpl = PROMPT_TEMPLATES[Number(card.getAttribute('data-tpl-idx'))];
          if (tpl && el('aiPromptInput')) {
            el('aiPromptInput').value = tpl.text;
            closeModal('aiTemplatesModal');
            el('aiPromptInput').focus();
            renderComposerState();
          }
        }
      });
    }

    var openHelpBtn = el('aiShortcutsBtn');
    if (openHelpBtn) openHelpBtn.addEventListener('click', function () { openModal('aiShortcutsModal'); });

    // Close modals by backdrop or [data-close-ai-modal]
    document.addEventListener('click', function (e) {
      var closeBtn = e.target.closest('[data-close-ai-modal]');
      if (closeBtn) {
        closeModal(closeBtn.getAttribute('data-close-ai-modal'));
        return;
      }
      if (e.target.classList && e.target.classList.contains('sos-ai-modal')) {
        e.target.classList.remove('open');
      }
    });

    // Keyboard shortcuts when AI section active
    document.addEventListener('keydown', function (e) {
      var aiSec = el('ai-section');
      if (!aiSec || !aiSec.classList.contains('active')) return;
      if (e.ctrlKey && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        if (el('aiToggleSidebarBtn')) el('aiToggleSidebarBtn').click();
      } else if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'o') {
        e.preventDefault();
        createNewConversation();
      } else if (e.ctrlKey && e.key.toLowerCase() === 'f') {
        e.preventDefault();
        if (el('aiSearchChatBtn')) el('aiSearchChatBtn').click();
      }
    });
  }

  function handleMessageAction(act, msgId) {
    var conv = getActiveConv();
    if (!conv) return;
    var idx = conv.messages.findIndex(function (m) { return m.id === msgId; });
    if (idx === -1) return;
    var msg = conv.messages[idx];

    if (act === 'copy') {
      navigator.clipboard.writeText(msg.content || '');
      showAiToast('Đã sao chép nội dung', '', 'success');
    } else if (act === 'speak') {
      speakText(msg.content);
    } else if (act === 'like' || act === 'dislike') {
      msg.reaction = msg.reaction === act ? null : act;
      saveConversations();
      renderMessages();
    } else if (act === 'delete') {
      conv.messages.splice(idx, 1);
      saveConversations();
      renderMessages();
      renderSidebar();
    } else if (act === 'edit') {
      var edited = prompt('Chỉnh sửa câu hỏi của bạn:', msg.content);
      if (edited && edited.trim()) {
        var atts = msg.attachments || [];
        conv.messages = conv.messages.slice(0, idx);
        sendMessage(edited.trim(), atts);
      }
    } else if (act === 'regen') {
      var lastUser = null;
      for (var i = conv.messages.length - 1; i >= 0; i--) {
        if (conv.messages[i].role === 'user') { lastUser = conv.messages[i]; break; }
      }
      if (!lastUser) return;
      if (msg.role === 'assistant') conv.messages.splice(idx, 1);
      state.isGenerating = true;
      renderMessages();
      renderComposerState();
      global.SOSMAP_AI_ENGINE.generateAssistantResponse(
        lastUser.content,
        lastUser.attachments || [],
        state.settings,
        { includeMapContext: state.includeMapContext }
      ).then(streamAssistantReply).catch(function (err) {
        state.isGenerating = false;
        renderComposerState();
        showAiToast('Lỗi tạo lại', err && err.message ? err.message : '', 'error');
      });
    }
  }

  function previewAttachment(att) {
    if (att.category === 'image' && att.previewUrl) {
      if (el('aiLightboxImg')) el('aiLightboxImg').src = att.previewUrl;
      if (el('aiLightboxTitle')) el('aiLightboxTitle').textContent = att.name;
      openModal('aiImageLightboxModal');
    } else {
      if (el('aiDocViewerTitle')) el('aiDocViewerTitle').textContent = att.name;
      if (el('aiDocViewerBody')) {
        el('aiDocViewerBody').textContent = att.fileContent || ('Tệp ' + att.name + ' (' + (att.size / 1024).toFixed(1) + ' KB) — sẵn sàng gửi lên Backend RAG để bóc tách.');
      }
      openModal('aiDocViewerModal');
    }
  }

  function init() {
    loadPersistedState();
    bindEvents();
    renderAll();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  global.SOSMAP_AI = {
    onActivate: onActivate,
    open: navigateToAiSection,
    createNewConversation: createNewConversation
  };
})(window);
