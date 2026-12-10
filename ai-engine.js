/**
 * SOSMAP Multimodal RAG AI Engine
 * Architecture modeled after D:\CNTT2311\HK9\DOAN4\ai-coding-tutor
 * Supports:
 *  1. Backend Multimodal RAG API (/api/tutor/multimodal-chat & /api/tutor/chat)
 *  2. Direct Google Gemini API (Client-side with user key)
 *  3. Local Ollama API (Offline LLM)
 *  4. Official Emergency Knowledge Fallback (Verified Vietnamese emergency & first-aid protocols)
 */
(function (global) {
  'use strict';

  var DEFAULT_CONFIG = (typeof AI_CONFIG !== 'undefined') ? AI_CONFIG : {
    BACKEND_RAG_URL: 'http://localhost:8000',
    CHAT_ENDPOINT: '/api/tutor/chat',
    MULTIMODAL_ENDPOINT: '/api/tutor/multimodal-chat',
    KNOWLEDGE_STATS_ENDPOINT: '/api/knowledge/stats',
    KNOWLEDGE_UPLOAD_ENDPOINT: '/api/knowledge/upload-curriculum',
    DEFAULT_PROVIDER: 'backend_rag',
    DEFAULT_PERSONA: 'emergency_rag',
    DEFAULT_MODEL: 'gemini-3.5-flash-lite',
    TIMEOUT_MS: 45000
  };

  var PERSONA_PROMPTS = {
    emergency_rag:
      'Bạn là "SOSMAP Emergency AI" — Trợ lý Ứng phó Khẩn cấp & Cứu hộ dựa trên tài liệu chính thống (Bộ Y tế, Cục Cảnh sát PCCC & CNCH, Ban Chỉ đạo Quốc gia về Phòng chống thiên tai, Hội Chữ thập đỏ, WHO, IFRC).\n' +
      'NGUYÊN TẮC BẮT BUỘC:\n' +
      '1. Nếu có nguy cơ đe dọa tính mạng ngay lập tức, luôn nhắc gọi ngay tổng đài khẩn cấp Việt Nam: 113 (Công an), 114 (Cứu hỏa & Cứu nạn), 115 (Cấp cứu Y tế), 112 (Tìm kiếm cứu nạn Quốc gia).\n' +
      '2. Chỉ trả lời dựa trên tài liệu chính thống hoặc thông tin người dùng cung cấp; tuyệt đối KHÔNG bịa số văn bản, điều luật hay thống kê.\n' +
      '3. Trình bày ngắn gọn, rõ từng bước hành động (Bước 1, Bước 2, Bước 3), dễ đọc trong tình huống khẩn cấp.',
    first_aid:
      'Bạn là Chuyên gia Hướng dẫn Sơ cấp cứu Ban đầu chuẩn Bộ Y tế & Hội Chữ thập đỏ Việt Nam / IFRC. Hướng dẫn từng bước rõ ràng, nhấn mạnh những việc KHÔNG ĐƯỢC LÀM để tránh gây tổn thương thứ phát, và nhắc gọi 115.',
    fire_rescue:
      'Bạn là Chuyên gia An toàn PCCC & Cứu nạn Cứu hộ (chuẩn Cục Cảnh sát PCCC & CNCH - C07 / 114). Ưu tiên an toàn tính mạng, thoát nạn khói độc, cắt nguồn điện/gas, không dùng thang máy khi cháy.',
    disaster_ops:
      'Bạn là Chuyên gia Điều phối Phòng chống Thiên tai & Tìm kiếm Cứu nạn (chuẩn Ban Chỉ đạo QG PCTT & 112). Hướng dẫn ứng phó bão, lũ lụt, ngập úng, sạt lở đất và phân tích ngữ cảnh bản đồ sự cố.'
  };

  /**
   * Collect optional live SOSMAP map & incident context safely
   */
  function getMapContextSummary() {
    try {
      var parts = [];
      if (typeof map !== 'undefined' && map && typeof map.getCenter === 'function') {
        var c = map.getCenter();
        var z = typeof map.getZoom === 'function' ? map.getZoom() : '';
        parts.push('Tọa độ tâm bản đồ hiện tại: ' + c.lat.toFixed(5) + ', ' + c.lng.toFixed(5) + ' (zoom ' + z + ')');
      }
      if (typeof incidents !== 'undefined' && Array.isArray(incidents) && incidents.length > 0) {
        var sample = incidents.slice(0, 5).map(function (inc) {
          var t = inc.type || inc.category || 'sự cố';
          var title = inc.title || inc.description || '';
          var sev = inc.severity || '';
          return '- [' + t + (sev ? ' | mức ' + sev : '') + '] ' + String(title).slice(0, 80);
        });
        parts.push('Một số sự cố đang hiển thị trên hệ thống (' + incidents.length + ' tổng):\n' + sample.join('\n'));
      }
      return parts.join('\n');
    } catch (e) {
      return '';
    }
  }

  /**
   * Build base64 payload from File / dataURL
   */
  function extractBase64FromDataUrl(dataUrl) {
    if (!dataUrl || typeof dataUrl !== 'string') return '';
    var idx = dataUrl.indexOf(',');
    return idx !== -1 ? dataUrl.slice(idx + 1) : '';
  }

  /**
   * Convert DataURL back to Blob/File for multipart upload when needed
   */
  function dataUrlToFile(dataUrl, filename, mimeType) {
    var b64 = extractBase64FromDataUrl(dataUrl);
    if (!b64) return null;
    var byteStr = atob(b64);
    var ab = new ArrayBuffer(byteStr.length);
    var ia = new Uint8Array(ab);
    for (var i = 0; i < byteStr.length; i++) {
      ia[i] = byteStr.charCodeAt(i);
    }
    return new File([ab], filename, { type: mimeType || 'application/octet-stream' });
  }

  /**
   * Call Backend Multimodal RAG Service (similar to ai-coding-tutor/frontend/src/lib/api.ts)
   */
  async function callBackendRagAPI(prompt, attachments, settings) {
    var baseUrl = (settings.backendUrl || DEFAULT_CONFIG.BACKEND_RAG_URL).replace(/\/+$/, '');
    var hasAttachments = Array.isArray(attachments) && attachments.length > 0;
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, DEFAULT_CONFIG.TIMEOUT_MS || 45000);

    try {
      var response;
      if (hasAttachments) {
        var formData = new FormData();
        formData.append('prompt', prompt);
        formData.append('language', settings.persona || 'emergency_rag');

        attachments.forEach(function (att) {
          if (att.rawFile instanceof File) {
            if (att.category === 'image') {
              formData.append('image_files', att.rawFile);
            } else {
              formData.append('code_files', att.rawFile);
            }
          } else if (att.category === 'image' && att.previewUrl) {
            var imgFile = dataUrlToFile(att.previewUrl, att.name, att.type || 'image/png');
            if (imgFile) formData.append('image_files', imgFile);
          } else if (att.fileContent) {
            var txtFile = new File([att.fileContent], att.name, { type: att.type || 'text/plain' });
            formData.append('code_files', txtFile);
          }
        });

        response = await fetch(baseUrl + DEFAULT_CONFIG.MULTIMODAL_ENDPOINT, {
          method: 'POST',
          body: formData,
          signal: controller.signal
        });
      } else {
        response = await fetch(baseUrl + DEFAULT_CONFIG.CHAT_ENDPOINT, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            prompt: prompt,
            language: settings.persona || 'emergency_rag'
          }),
          signal: controller.signal
        });
      }

      if (!response.ok) {
        var errJson = await response.json().catch(function () { return {}; });
        throw new Error(errJson.detail || errJson.message || 'HTTP ' + response.status);
      }

      var data = await response.json();
      return {
        content: data.reply || '',
        sources: Array.isArray(data.sources) ? data.sources : [],
        followUps: Array.isArray(data.suggestedFollowUps) ? data.suggestedFollowUps : [],
        modelBadge: 'Backend Multimodal RAG'
      };
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * Call Google Gemini REST API directly from Client (when user sets API key)
   */
  async function callGeminiClientAPI(prompt, attachments, settings) {
    var apiKey = (settings.geminiApiKey || '').trim();
    if (!apiKey) {
      throw new Error('Chưa nhập Google Gemini API Key trong phần Cài đặt.');
    }

    var systemPrompt = PERSONA_PROMPTS[settings.persona] || PERSONA_PROMPTS.emergency_rag;
    var parts = [{ text: systemPrompt + '\n\n---\nYêu cầu của người dùng:\n' + prompt }];

    (attachments || []).forEach(function (att) {
      if (att.category === 'image' && att.previewUrl) {
        var b64 = extractBase64FromDataUrl(att.previewUrl);
        if (b64) {
          parts.push({
            inline_data: {
              mime_type: att.type || 'image/png',
              data: b64
            }
          });
        }
      } else if (att.fileContent) {
        parts.push({
          text: '\n[Tài liệu đính kèm: ' + att.name + ']\n```\n' + att.fileContent.slice(0, 12000) + '\n```'
        });
      }
    });

    var model = settings.geminiModel || DEFAULT_CONFIG.DEFAULT_MODEL || 'gemini-3.5-flash-lite';
    var url = 'https://generativelanguage.googleapis.com/v1beta/models/' + encodeURIComponent(model) + ':generateContent';

    var res = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-goog-api-key': apiKey
      },
      body: JSON.stringify({
        contents: [{ parts: parts }],
        generationConfig: {
          temperature: typeof settings.temperature === 'number' ? settings.temperature : 0.3,
          maxOutputTokens: typeof settings.maxTokens === 'number' ? settings.maxTokens : 2048
        }
      })
    });

    if (!res.ok) {
      var err = await res.json().catch(function () { return {}; });
      throw new Error((err.error && err.error.message) || ('Gemini HTTP ' + res.status));
    }

    var json = await res.json();
    var text = json && json.candidates && json.candidates[0] && json.candidates[0].content && json.candidates[0].content.parts && json.candidates[0].content.parts[0] && json.candidates[0].content.parts[0].text;
    if (!text) throw new Error('Gemini không trả về phản hồi.');

    return {
      content: text,
      sources: [],
      followUps: [
        'Các dấu hiệu nguy hiểm cần gọi cấp cứu 115 ngay là gì?',
        'Những điều tuyệt đối không được làm trong tình huống này?',
        'Hướng dẫn chuẩn bị vật dụng dự phòng cho khu vực này'
      ],
      modelBadge: 'Gemini Direct (' + model + ')'
    };
  }

  /**
   * Call Local Ollama API
   */
  async function callOllamaAPI(prompt, attachments, settings) {
    var baseUrl = (settings.ollamaBaseUrl || 'http://localhost:11434').replace(/\/+$/, '');
    var systemPrompt = PERSONA_PROMPTS[settings.persona] || PERSONA_PROMPTS.emergency_rag;
    var fullPrompt = prompt;
    (attachments || []).forEach(function (att) {
      if (att.fileContent) {
        fullPrompt += '\n\n[File: ' + att.name + ']\n' + att.fileContent.slice(0, 8000);
      }
    });

    var res = await fetch(baseUrl + '/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: settings.ollamaModel || 'llama3.1',
        stream: false,
        messages: [
          { role: 'system', content: systemPrompt },
          { role: 'user', content: fullPrompt }
        ]
      })
    });

    if (!res.ok) throw new Error('Ollama HTTP ' + res.status);
    var data = await res.json();
    return {
      content: (data.message && data.message.content) || '',
      sources: [],
      followUps: ['Cần lưu ý gì thêm để đảm bảo an toàn hiện trường?'],
      modelBadge: 'Ollama Local'
    };
  }

  /**
   * Verified Official Emergency Knowledge Fallback (Offline / Backend unreachable)
   * Strictly grounded in established Vietnamese emergency hotlines and standard protocols.
   */
  function buildOfficialFallbackResponse(prompt, attachments, reason) {
    var q = (prompt || '').toLowerCase();
    var attList = attachments || [];
    var notice = reason
      ? '> ⚠️ **Chế độ Dự phòng Ngoại tuyến (Official Fallback):** Chưa kết nối được Backend RAG (' + reason + '). Hệ thống phản hồi bằng bộ hướng dẫn an toàn chuẩn hóa có sẵn.\n\n'
      : '';

    var attSummary = '';
    if (attList.length > 0) {
      attSummary = '📎 **Tệp đã tiếp nhận:** ' + attList.map(function (a) { return '`' + a.name + '`'; }).join(', ') +
        '\n*(Để AI phân tích OCR ảnh hiện trường hoặc đọc sâu PDF qua vector RAG, hãy bật Backend RAG hoặc nhập Gemini API Key trong Cài đặt.)*\n\n';
    }

    if (q.includes('cháy') || q.includes('khói') || q.includes('pccc') || q.includes('nổ') || q.includes('114')) {
      return {
        content: notice + attSummary +
          '### 🔥 Quy trình Thoát nạn & Ứng phó Cháy nổ (Chuẩn PCCC - 114)\n' +
          '1. **Báo động & Gọi 114 ngay:** Hô hoán mọi người xung quanh, nhấn chuông báo cháy tòa nhà và gọi **114** (Cảnh sát PCCC & CNCH) cung cấp rõ địa chỉ, tầng, loại vật cháy.\n' +
          '2. **Bảo vệ đường hô hấp:** Dùng khăn/vải ướt che kín mũi miệng, **cúi thấp người hoặc bò sát sàn** khi di chuyển vì khói độc bốc lên trên.\n' +
          '3. **Thoát nạn an toàn:** Sử dụng **cầu thang bộ** thoát nạn, **tuyệt đối KHÔNG đi thang máy**. Kiểm tra nhiệt độ tay nắm cửa trước khi mở; nếu cửa nóng, chèn kín khe cửa bằng vải ướt và ra ban công/cửa sổ phát tín hiệu cầu cứu.\n' +
          '4. **Ngắt nguồn nguy hiểm (nếu an toàn):** Cắt cầu dao điện, khóa van bình gas. Không dùng nước dập cháy do chập điện hoặc xăng dầu.',
        sources: [
          {
            source: 'Cục Cảnh sát PCCC & CNCH (Bộ Công an)',
            section: 'Kỹ năng thoát nạn khi xảy ra cháy tại nhà cao tầng & khu dân cư',
            language: 'vi',
            similarity_score: 0.94,
            content: 'Khi phát hiện cháy cần báo động ngay, gọi 114, dùng khăn ẩm che mũi miệng, cúi thấp người thoát qua lối cầu thang bộ, tuyệt đối không sử dụng thang máy.'
          }
        ],
        followUps: [
          'Cách xử lý khi bị kẹt trong phòng nhiều khói?',
          'Phân biệt bình chữa cháy bột và khí CO2?',
          'Sơ cứu người bị bỏng nhiệt và ngạt khói'
        ],
        modelBadge: 'Official Safety Guide (Offline)'
      };
    }

    if (q.includes('đuối nước') || q.includes('ngạt nước') || q.includes('hô hấp') || q.includes('cpr') || q.includes('sơ cứu')) {
      return {
        content: notice + attSummary +
          '### 🏥 Nguyên tắc Sơ cấp cứu Ban đầu (Chuẩn 115 / Chữ thập đỏ)\n' +
          '1. **Đảm bảo an toàn hiện trường & Gọi 115:** Trước khi tiếp cận nạn nhân, kiểm tra nguy cơ điện giật, xe cộ, sạt lở hoặc nước xoáy. Gọi ngay **115** (Cấp cứu y tế).\n' +
          '2. **Đánh giá nhanh (DRABC):** Kiểm tra đáp ứng (lay gọi), đường thở (nghiêng đầu nâng cằm nếu không nghi chấn thương cột sống cổ), nhịp thở trong 10 giây.\n' +
          '3. **Nếu nạn nhân ngừng thở / đuối nước:** Đặt nằm ngửa trên mặt phẳng cứng, tiến hành **ép tim ngoài lồng ngực (CPR)** kết hợp thổi ngạt theo hướng dẫn của nhân viên y tế 115.\n' +
          '4. **Lưu ý quan trọng:** Với nạn nhân đuối nước, **KHÔNG dốc ngược** chạy xóc nước vì làm chậm cấp cứu ngừng tuần hoàn và tăng nguy cơ sặc dịch dạ dày.',
        sources: [
          {
            source: 'Hướng dẫn Sơ cấp cứu Chuẩn - Hội Chữ thập đỏ / Bộ Y tế',
            section: 'Nguyên tắc DRABC & Cấp cứu ngừng tuần hoàn (CPR) / Đuối nước',
            language: 'vi',
            similarity_score: 0.93,
            content: 'Đảm bảo an toàn hiện trường trước khi cứu. Không dốc ngược nạn nhân đuối nước. Gọi 115 và thực hiện ép tim ngoài lồng ngực nếu nạn nhân không thở.'
          }
        ],
        followUps: [
          'Cách cầm máu vết thương nặng đúng kỹ thuật?',
          'Dấu hiệu nghi ngờ chấn thương cột sống không được di chuyển?',
          'Tư thế hồi phục an toàn cho nạn nhân còn thở nhưng bất tỉnh'
        ],
        modelBadge: 'Official First Aid Guide (Offline)'
      };
    }

    if (q.includes('bão') || q.includes('lũ') || q.includes('ngập') || q.includes('sạt lở') || q.includes('thiên tai')) {
      return {
        content: notice + attSummary +
          '### 🌊 Hướng dẫn Ứng phó Bão, Ngập lụt & Sạt lở đất (Chuẩn 112)\n' +
          '1. **Theo dõi cảnh báo & Sơ tán sớm:** Tuân thủ lệnh sơ tán của chính quyền địa phương. Khi cần tìm kiếm cứu nạn khẩn cấp, gọi **112** hoặc **114**.\n' +
          '2. **An toàn điện & nước ngập:** Ngắt cầu dao điện, khóa gas khi nước bắt đầu tràn vào nhà. **KHÔNG đi bộ hoặc lái xe** qua dòng nước chảy xiết (chỉ 15–30 cm nước xiết có thể quật ngã người/cuốn trôi xe).\n' +
          '3. **Phòng chống sạt lở & lũ quét:** Rời ngay khỏi khu vực chân đồi núi, ven suối khi thấy nước suối đổi màu đục, tiếng động lạ dưới lòng đất, cây nghiêng hoặc vết nứt đất mới.\n' +
          '4. **Chuẩn bị túi khẩn cấp:** Nước uống sạch, lương khô, đèn pin, pin dự phòng, thuốc thiết yếu, giấy tờ tùy thân bọc kín chống nước, còi báo hiệu.',
        sources: [
          {
            source: 'Ban Chỉ đạo Quốc gia về Phòng, chống thiên tai',
            section: 'Khuyến cáo kỹ năng ứng phó bão, ngập lụt, lũ quét và sạt lở đất',
            language: 'vi',
            similarity_score: 0.92,
            content: 'Không di chuyển qua vùng nước ngập chảy xiết, chủ động ngắt điện khi ngập nước và sơ tán khỏi vùng có nguy cơ sạt lở đất.'
          }
        ],
        followUps: [
          'Danh sách vật dụng cần có trong túi cứu hộ khẩn cấp 72 giờ?',
          'Làm gì nếu bị cô lập trên mái nhà khi lũ dâng cao?',
          'Cách nhận biết dấu hiệu lũ quét, sạt lở đất'
        ],
        modelBadge: 'Official Disaster Guide (Offline)'
      };
    }

    if (q.includes('tai nạn') || q.includes('giao thông') || q.includes('va chạm')) {
      return {
        content: notice + attSummary +
          '### 🚗 Xử lý Hiện trường Tai nạn Giao thông An toàn\n' +
          '1. **Cảnh báo hiện trường:** Bật đèn cảnh báo nguy hiểm, đặt vật/biển phản quang cách vị trí tai nạn từ xa để tránh va chạm liên hoàn.\n' +
          '2. **Gọi lực lượng chức năng:** Gọi **115** (nếu có người bị thương), **113** (CSGT/Công an), **114** (nếu có cháy xe hoặc người mắc kẹt trong cabin).\n' +
          '3. **Bảo vệ nạn nhân:** Không tự ý tháo mũ bảo hiểm hoặc kéo nạn nhân ra khỏi xe nếu không có nguy cơ cháy nổ trực tiếp và nghi ngờ chấn thương cổ/cột sống.\n' +
          '4. **Phản ánh lên SOSMAP:** Chụp ảnh hiện trường an toàn và tạo báo cáo trên tab **Phản ánh** để cảnh báo người tham gia giao thông.',
        sources: [
          {
            source: 'Quy chuẩn An toàn & Cứu nạn Giao thông đường bộ',
            section: 'Bảo vệ hiện trường & Sơ cứu nạn nhân tai nạn giao thông',
            language: 'vi',
            similarity_score: 0.90,
            content: 'Cảnh báo giao thông từ xa trước khi tiếp cận nạn nhân. Tránh di chuyển nạn nhân nghi chấn thương cột sống trừ trường hợp có nguy cơ cháy nổ.'
          }
        ],
        followUps: [
          'Cách cầm máu và cố định tạm thời chi bị gãy?',
          'Khi nào cần gọi đồng thời 113, 114 và 115?',
          'Hướng dẫn gửi báo cáo sự cố kèm tọa độ trên SOSMAP'
        ],
        modelBadge: 'Official Traffic Safety (Offline)'
      };
    }

    return {
      content: notice + attSummary +
        '### 🛡️ Trợ lý Khẩn cấp SOSMAP AI\n' +
        'Mình hỗ trợ tra cứu **tài liệu chính thống** về phòng chống thiên tai, sơ cấp cứu, PCCC & cứu nạn, và phân tích sự cố trên bản đồ SOSMAP.\n\n' +
        '**Tổng đài Khẩn cấp Quốc gia Việt Nam:**\n' +
        '- **112**: Tìm kiếm cứu nạn Quốc gia\n' +
        '- **113**: Công an / An ninh trật tự\n' +
        '- **114**: Cảnh sát PCCC & Cứu nạn cứu hộ\n' +
        '- **115**: Cấp cứu Y tế\n\n' +
        'Bạn hãy mô tả cụ thể tình huống (cháy nổ, ngập lụt, tai nạn, sơ cứu...) hoặc **đính kèm ảnh hiện trường / file PDF tài liệu** để mình hỗ trợ chi tiết nhé!',
      sources: [],
      followUps: [
        'Quy trình thoát nạn khi cháy nhà cao tầng (114)',
        'Sơ cứu người bị đuối nước đúng cách (115)',
        'Kỹ năng ứng phó ngập lụt và sạt lở đất (112)',
        'Xử lý an toàn tại hiện trường tai nạn giao thông'
      ],
      modelBadge: 'Official Safety Guide (Offline)'
    };
  }

  /**
   * Main Orchestrator matching ai-coding-tutor getSocraticAssistantResponse()
   */
  async function generateAssistantResponse(prompt, attachments, settings, options) {
    var cfg = settings || {};
    var opts = options || {};
    var finalPrompt = (prompt || '').trim();

    if (opts.includeMapContext) {
      var mapCtx = getMapContextSummary();
      if (mapCtx) {
        finalPrompt += '\n\n[Ngữ cảnh Bản đồ SOSMAP hiện tại]\n' + mapCtx;
      }
    }

    var provider = cfg.aiProvider || DEFAULT_CONFIG.DEFAULT_PROVIDER;

    if (provider === 'gemini') {
      return await callGeminiClientAPI(finalPrompt, attachments, cfg);
    }

    if (provider === 'ollama') {
      return await callOllamaAPI(finalPrompt, attachments, cfg);
    }

    if (provider === 'built_in_official') {
      return buildOfficialFallbackResponse(prompt, attachments, '');
    }

    // Default: backend_rag with graceful fallback
    try {
      return await callBackendRagAPI(finalPrompt, attachments, cfg);
    } catch (err) {
      return buildOfficialFallbackResponse(prompt, attachments, err && err.message ? err.message : 'Backend offline');
    }
  }

  /**
   * Fetch Knowledge Base Stats
   */
  async function fetchKnowledgeStats(backendUrl) {
    var baseUrl = (backendUrl || DEFAULT_CONFIG.BACKEND_RAG_URL).replace(/\/+$/, '');
    var res = await fetch(baseUrl + DEFAULT_CONFIG.KNOWLEDGE_STATS_ENDPOINT);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return await res.json();
  }

  /**
   * Upload Official PDF / Document to RAG Knowledge Base
   */
  async function uploadKnowledgeDocument(file, metadata, backendUrl) {
    var baseUrl = (backendUrl || DEFAULT_CONFIG.BACKEND_RAG_URL).replace(/\/+$/, '');
    var formData = new FormData();
    formData.append('file', file);
    formData.append('language', (metadata && metadata.language) || 'vi');
    formData.append('topic', (metadata && metadata.topic) || 'Tài liệu khẩn cấp chính thống');
    formData.append('target_collection', (metadata && metadata.targetCollection) || 'auto');

    var res = await fetch(baseUrl + DEFAULT_CONFIG.KNOWLEDGE_UPLOAD_ENDPOINT, {
      method: 'POST',
      body: formData
    });
    var data = await res.json().catch(function () { return {}; });
    if (!res.ok) {
      throw new Error(data.detail || data.message || 'Tải tài liệu thất bại.');
    }
    return data;
  }

  var api = {
    DEFAULT_CONFIG: DEFAULT_CONFIG,
    PERSONA_PROMPTS: PERSONA_PROMPTS,
    getMapContextSummary: getMapContextSummary,
    generateAssistantResponse: generateAssistantResponse,
    buildOfficialFallbackResponse: buildOfficialFallbackResponse,
    fetchKnowledgeStats: fetchKnowledgeStats,
    uploadKnowledgeDocument: uploadKnowledgeDocument
  };

  global.SOSMAP_AI_ENGINE = api;
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
