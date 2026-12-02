import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import express from 'express';
import pino from 'pino';
import QRCode from 'qrcode';
import makeWASocket, {
  useMultiFileAuthState,
  makeCacheableSignalKeyStore,
  DisconnectReason,
  fetchLatestBaileysVersion,
  Browsers,
} from '@whiskeysockets/baileys';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
app.use(express.json({ limit: '25mb' }));

const PORT = Number(process.env.PORT || 3001);
const AUTH_BASE_DIR = process.env.AUTH_DIR || path.join(__dirname, 'auth_data');
const API_WEBHOOK_URL = (process.env.API_WEBHOOK_URL || 'http://api:8000/messaging/whatsapp/webhook/receipt').trim();
fs.mkdirSync(AUTH_BASE_DIR, { recursive: true });

const logger = pino({ level: process.env.LOG_LEVEL || 'warn' });

const sessions = new Map();
const sentMessageStore = new Map();
const receiptStore = new Map();
const MAX_STORED_MESSAGES = 500;

const ACK_PRIORITY = {
  PENDING: 1,
  SERVER_ACK: 2,
  DELIVERED: 3,
  READ: 4,
};

function mapNumericAckToStatus(ack) {
  // Baileys WAMessageStatus: 0=ERROR, 1=PENDING, 2=SERVER_ACK, 3=DELIVERY_ACK, 4=READ, 5=PLAYED
  const n = Number(ack);
  if (n >= 4) return 'READ';
  if (n === 3) return 'DELIVERED';
  if (n === 2) return 'SERVER_ACK';
  return null;
}

async function notifyApiReceipt(sessionName, messageId, deliveryStatus) {
  if (!messageId || !deliveryStatus) return;
  const nowIso = new Date().toISOString();
  const prev = receiptStore.get(messageId) || {
    message_id: messageId,
    session_name: sessionName,
    delivery_status: 'SERVER_ACK',
    delivered_at: null,
    read_at: null,
    updated_at: nowIso,
  };

  if ((ACK_PRIORITY[deliveryStatus] || 0) < (ACK_PRIORITY[prev.delivery_status] || 0)) {
    return;
  }

  const next = {
    ...prev,
    delivery_status: deliveryStatus,
    delivered_at:
      prev.delivered_at || (deliveryStatus === 'DELIVERED' || deliveryStatus === 'READ' ? nowIso : null),
    read_at: prev.read_at || (deliveryStatus === 'READ' ? nowIso : null),
    updated_at: nowIso,
  };
  receiptStore.set(messageId, next);
  if (receiptStore.size > MAX_STORED_MESSAGES) {
    const oldest = receiptStore.keys().next().value;
    if (oldest) receiptStore.delete(oldest);
  }

  try {
    await fetch(API_WEBHOOK_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(next),
    });
  } catch (err) {
    console.warn(`[WhatsApp Bridge v7] Receipt webhook post failed for ${messageId}:`, err?.message);
  }
}

function rememberSentMessage(sessionName, fullMsg) {
  const id = fullMsg?.key?.id;
  if (!id || !fullMsg?.message) return;
  const k = `${sessionName}:${id}`;
  sentMessageStore.set(k, fullMsg.message);
  if (sentMessageStore.size > MAX_STORED_MESSAGES) {
    const oldestKey = sentMessageStore.keys().next().value;
    if (oldestKey) sentMessageStore.delete(oldestKey);
  }
}

function lookupSentMessage(sessionName, key) {
  const id = key?.id;
  if (!id) return undefined;
  return sentMessageStore.get(`${sessionName}:${id}`);
}

function sanitizeSessionName(raw) {
  return String(raw || 'default').replace(/[^a-zA-Z0-9_-]/g, '_');
}

function getSessionDir(sessionName) {
  return path.join(AUTH_BASE_DIR, sanitizeSessionName(sessionName));
}

function extractPhoneFromJid(jid) {
  if (!jid) return null;
  const userPart = String(jid).split('@')[0];
  const digits = userPart.split(':')[0].replace(/\D/g, '');
  return digits || null;
}

function serializeSession(sessionName) {
  const s = sessions.get(sessionName);
  if (!s) {
    return {
      session_name: sessionName,
      status: 'DISCONNECTED',
      phone_number: null,
      profile_name: null,
      qr_code_base64: null,
      qr_text: null,
      bridge_online: true,
    };
  }
  return {
    session_name: sessionName,
    status: s.status,
    phone_number: s.phoneNumber || null,
    profile_name: s.profileName || null,
    qr_code_base64: s.status === 'QR_READY' ? s.qrCodeBase64 : null,
    qr_text: s.status === 'QR_READY' ? s.qrText : null,
    last_error: s.lastError || null,
    bridge_online: true,
  };
}

/**
 * Strictly checks on WhatsApp servers if the phone number has an active WhatsApp account.
 * Handles Brazilian 9th digit variations automatically.
 */
async function verifyNumberOnWhatsApp(sock, rawDigits) {
  let digits = String(rawDigits || '').replace(/\D/g, '');
  if (!digits || digits.length < 10) {
    return { exists: false, jid: null, error: 'Número de telefone inválido (informe DDD + número).' };
  }
  if ((digits.length === 10 || digits.length === 11) && !digits.startsWith('55')) {
    digits = '55' + digits;
  }

  const candidates = [digits];
  if (digits.startsWith('55') && digits.length === 13 && digits[4] === '9') {
    candidates.push(digits.slice(0, 4) + digits.slice(5));
  } else if (digits.startsWith('55') && digits.length === 12) {
    candidates.push(digits.slice(0, 4) + '9' + digits.slice(4));
  }

  for (const cand of candidates) {
    const res = await sock.onWhatsApp(cand);
    if (Array.isArray(res) && res.length > 0 && res[0]?.exists && res[0]?.jid) {
      return { exists: true, jid: res[0].jid, matched_phone: cand };
    }
  }

  return {
    exists: false,
    jid: null,
    error: `O número ${rawDigits} não possui conta ativa no WhatsApp.`,
  };
}

async function destroySocket(state, clearFiles = false) {
  if (!state) return;
  state.manualStop = true;
  if (state.reconnectTimer) {
    clearTimeout(state.reconnectTimer);
    state.reconnectTimer = null;
  }
  if (state.sock) {
    try {
      state.sock.ev.removeAllListeners();
      state.sock.end(undefined);
    } catch (_) {}
    state.sock = null;
  }
  if (clearFiles && state.dir) {
    try {
      fs.rmSync(state.dir, { recursive: true, force: true });
    } catch (_) {}
  }
}

async function startSession(sessionName, { resetAuth = false } = {}) {
  const safeName = sanitizeSessionName(sessionName);
  const existing = sessions.get(safeName);

  if (existing && !resetAuth) {
    if (existing.status === 'CONNECTED' || (existing.status === 'QR_READY' && existing.qrCodeBase64)) {
      return existing;
    }
  }

  if (existing) {
    await destroySocket(existing, resetAuth);
  }

  const sessionDir = getSessionDir(safeName);
  if (resetAuth) {
    fs.rmSync(sessionDir, { recursive: true, force: true });
  }
  fs.mkdirSync(sessionDir, { recursive: true });

  const state = {
    sessionName: safeName,
    dir: sessionDir,
    status: 'CONNECTING',
    qrText: null,
    qrCodeBase64: null,
    phoneNumber: null,
    profileName: null,
    lastError: null,
    sock: null,
    manualStop: false,
    reconnectTimer: null,
    firstQrResolvers: [],
  };
  sessions.set(safeName, state);

  const resolveWaiters = () => {
    const waiters = state.firstQrResolvers.splice(0);
    for (const fn of waiters) {
      try {
        fn(state);
      } catch (_) {}
    }
  };

  const connectSocket = async () => {
    const { state: authState, saveCreds } = await useMultiFileAuthState(sessionDir);

    let version;
    try {
      const latest = await fetchLatestBaileysVersion();
      version = latest?.version;
    } catch (err) {
      console.warn('[WhatsApp Bridge v7] Could not fetch latest WA version, using default:', err?.message);
    }

    const sock = makeWASocket({
      ...(version ? { version } : {}),
      auth: {
        creds: authState.creds,
        keys: makeCacheableSignalKeyStore(authState.keys, logger),
      },
      logger,
      printQRInTerminal: false,
      browser: Browsers.ubuntu('Chrome'),
      syncFullHistory: false,
      markOnlineOnConnect: false,
      generateHighQualityLinkPreview: false,
      getMessage: async (key) => {
        const stored = lookupSentMessage(safeName, key);
        if (stored) {
          console.log(`[WhatsApp Bridge v7] [${safeName}] Fulfilled E2EE retry getMessage for ${key?.id}`);
          return stored;
        }
        return undefined;
      },
    });

    state.sock = sock;
    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('messages.upsert', ({ messages }) => {
      if (!Array.isArray(messages)) return;
      for (const m of messages) {
        if (m?.key?.fromMe && m?.message) {
          rememberSentMessage(safeName, m);
        }
      }
    });

    // Track official WhatsApp ACK updates (✓ SERVER_ACK, ✓✓ DELIVERED, ✓✓ READ)
    sock.ev.on('messages.update', (updates) => {
      if (!Array.isArray(updates)) return;
      for (const item of updates) {
        const msgId = item?.key?.id;
        const mapped = mapNumericAckToStatus(item?.update?.status);
        if (msgId && mapped) {
          console.log(`[WhatsApp Bridge v7] [${safeName}] Receipt update for ${msgId}: ${mapped}`);
          notifyApiReceipt(safeName, msgId, mapped);
        }
      }
    });

    sock.ev.on('message-receipt.update', (updates) => {
      if (!Array.isArray(updates)) return;
      for (const item of updates) {
        const msgId = item?.key?.id;
        const receipt = item?.receipt || {};
        if (!msgId) continue;
        if (receipt.readTimestamp) {
          notifyApiReceipt(safeName, msgId, 'READ');
        } else if (receipt.receiptTimestamp) {
          notifyApiReceipt(safeName, msgId, 'DELIVERED');
        }
      }
    });

    sock.ev.on('connection.update', async (update) => {
      const { connection, lastDisconnect, qr } = update;

      if (qr) {
        try {
          const dataUrl = await QRCode.toDataURL(qr, {
            errorCorrectionLevel: 'M',
            margin: 2,
            width: 300,
          });
          state.qrText = qr;
          state.qrCodeBase64 = dataUrl;
          state.status = 'QR_READY';
          state.lastError = null;
          console.log(`[WhatsApp Bridge v7] [${safeName}] Real WhatsApp QR generated.`);
          resolveWaiters();
        } catch (qrErr) {
          console.error('[WhatsApp Bridge v7] QR encode error:', qrErr);
        }
      }

      if (connection === 'open') {
        state.status = 'CONNECTED';
        state.qrText = null;
        state.qrCodeBase64 = null;
        state.lastError = null;
        state.phoneNumber = extractPhoneFromJid(sock.user?.id);
        state.profileName = sock.user?.name || sock.user?.verifiedName || null;
        console.log(`[WhatsApp Bridge v7] [${safeName}] Connected as ${state.phoneNumber} (${state.profileName || ''})`);
        resolveWaiters();
      }

      if (connection === 'close') {
        const statusCode = lastDisconnect?.error?.output?.statusCode;
        const reasonMsg = lastDisconnect?.error?.message || `code ${statusCode || 'unknown'}`;
        console.warn(`[WhatsApp Bridge v7] [${safeName}] Connection closed (${statusCode}): ${reasonMsg}`);

        if (state.manualStop) {
          state.status = 'DISCONNECTED';
          resolveWaiters();
          return;
        }

        const loggedOut = statusCode === DisconnectReason.loggedOut || statusCode === 401;
        if (loggedOut) {
          state.status = 'DISCONNECTED';
          state.qrText = null;
          state.qrCodeBase64 = null;
          state.phoneNumber = null;
          state.profileName = null;
          state.lastError = 'Sessão desconectada pelo aparelho. Gere um novo QR Code.';
          try {
            fs.rmSync(sessionDir, { recursive: true, force: true });
          } catch (_) {}
          resolveWaiters();
          return;
        }

        state.reconnectTimer = setTimeout(() => {
          if (!state.manualStop) {
            connectSocket().catch((err) => {
              state.lastError = err?.message || String(err);
              state.status = 'DISCONNECTED';
              resolveWaiters();
            });
          }
        }, 1800);
      }
    });
  };

  await connectSocket();
  return state;
}

function waitForQrOrConnect(state, timeoutMs = 12000) {
  if (state.status === 'CONNECTED' || (state.status === 'QR_READY' && state.qrCodeBase64)) {
    return Promise.resolve(state);
  }
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(state), timeoutMs);
    state.firstQrResolvers.push(() => {
      clearTimeout(timer);
      resolve(state);
    });
  });
}

// Auto-restore persisted sessions on startup
(async () => {
  try {
    const entries = fs.readdirSync(AUTH_BASE_DIR, { withFileTypes: true });
    for (const entry of entries) {
      if (entry.isDirectory()) {
        const credsPath = path.join(AUTH_BASE_DIR, entry.name, 'creds.json');
        const v7Marker = path.join(AUTH_BASE_DIR, entry.name, '.baileys_v7');
        if (fs.existsSync(credsPath)) {
          if (!fs.existsSync(v7Marker)) {
            console.log(`[WhatsApp Bridge v7] Clearing legacy v6 auth dir for ${entry.name} so clean v7 LID keys are created.`);
            fs.rmSync(path.join(AUTH_BASE_DIR, entry.name), { recursive: true, force: true });
            continue;
          }
          console.log(`[WhatsApp Bridge v7] Restoring persisted v7 session: ${entry.name}`);
          startSession(entry.name).catch((err) =>
            console.error(`[WhatsApp Bridge v7] Failed to restore ${entry.name}:`, err)
          );
        }
      }
    }
  } catch (err) {
    console.warn('[WhatsApp Bridge v7] Startup restore check error:', err?.message);
  }
})();

app.get('/health', (_req, res) => {
  res.json({ ok: true, baileys: 'v7', active_sessions: sessions.size });
});

app.get('/sessions/:sessionName/status', (req, res) => {
  const safeName = sanitizeSessionName(req.params.sessionName);
  res.json(serializeSession(safeName));
});

app.get('/sessions/:sessionName/messages/:messageId/status', (req, res) => {
  const rec = receiptStore.get(req.params.messageId);
  if (!rec) {
    return res.status(404).json({ found: false });
  }
  res.json({ found: true, ...rec });
});

app.get('/sessions/:sessionName/check-number/:phone', async (req, res) => {
  const safeName = sanitizeSessionName(req.params.sessionName);
  const state = sessions.get(safeName);
  if (!state || state.status !== 'CONNECTED' || !state.sock) {
    return res.status(409).json({
      exists: false,
      code: 'NOT_CONNECTED',
      error: 'Sessão WhatsApp não está conectada.',
    });
  }
  try {
    const check = await verifyNumberOnWhatsApp(state.sock, req.params.phone);
    res.json(check);
  } catch (err) {
    res.status(500).json({ exists: false, error: err?.message || 'Erro ao verificar número no WhatsApp.' });
  }
});

app.post('/sessions/:sessionName/connect', async (req, res) => {
  const safeName = sanitizeSessionName(req.params.sessionName);
  const forceReset = Boolean(req.body?.reset);
  try {
    const existing = sessions.get(safeName);
    const shouldReset = forceReset || (existing && existing.status === 'DISCONNECTED');
    const state = await startSession(safeName, { resetAuth: shouldReset });
    fs.writeFileSync(path.join(getSessionDir(safeName), '.baileys_v7'), '1');
    await waitForQrOrConnect(state, 12000);
    res.json(serializeSession(safeName));
  } catch (err) {
    console.error(`[WhatsApp Bridge v7] Error starting session ${safeName}:`, err);
    res.status(500).json({ error: err?.message || 'Erro ao iniciar sessão WhatsApp.' });
  }
});

app.post('/sessions/:sessionName/disconnect', async (req, res) => {
  const safeName = sanitizeSessionName(req.params.sessionName);
  const existing = sessions.get(safeName);
  if (existing) {
    try {
      if (existing.sock && existing.status === 'CONNECTED') {
        await existing.sock.logout().catch(() => {});
      }
    } finally {
      await destroySocket(existing, true);
      sessions.delete(safeName);
    }
  } else {
    fs.rmSync(getSessionDir(safeName), { recursive: true, force: true });
  }
  res.json(serializeSession(safeName));
});

app.post('/sessions/:sessionName/send', async (req, res) => {
  const safeName = sanitizeSessionName(req.params.sessionName);
  const { phone, message, document_base64, file_name, mimetype } = req.body || {};

  const digits = String(phone || '').replace(/\D/g, '');
  if (!digits || (!message && !document_base64)) {
    return res.status(400).json({ success: false, error: 'Parâmetros phone e message (ou document_base64) são obrigatórios.' });
  }

  let state = sessions.get(safeName);
  if (
    (!state || state.status !== 'CONNECTED' || !state.sock) &&
    fs.existsSync(path.join(getSessionDir(safeName), 'creds.json')) &&
    fs.existsSync(path.join(getSessionDir(safeName), '.baileys_v7'))
  ) {
    state = await startSession(safeName).catch(() => null);
    if (state) {
      await waitForQrOrConnect(state, 8000);
    }
  }

  if (!state || state.status !== 'CONNECTED' || !state.sock) {
    return res.status(409).json({
      success: false,
      code: 'NOT_CONNECTED',
      error: 'Sessão WhatsApp não está conectada. Escaneie o QR Code em Segurança > Mensageria.',
    });
  }

  try {
    // 1. Strict check: verify if phone number actually has an active WhatsApp account
    const check = await verifyNumberOnWhatsApp(state.sock, digits);
    if (!check.exists || !check.jid) {
      return res.status(422).json({
        success: false,
        code: 'NO_WHATSAPP',
        error: `O número ${phone} não possui conta ativa no WhatsApp. Confira o DDD/número ou envie por e-mail.`,
      });
    }

    const targetJid = check.jid;
    await state.sock.presenceSubscribe(targetJid).catch(() => {});
    let sentMsg;
    if (document_base64) {
      const pdfBuffer = Buffer.from(String(document_base64), 'base64');
      sentMsg = await state.sock.sendMessage(targetJid, {
        document: pdfBuffer,
        mimetype: String(mimetype || 'application/pdf'),
        fileName: String(file_name || 'Proposta_Comercial.pdf'),
        caption: message ? String(message) : undefined,
      });
    } else {
      sentMsg = await state.sock.sendMessage(targetJid, {
        text: String(message),
        linkPreview: null,
      });
    }
    const messageId = sentMsg?.key?.id || null;
    rememberSentMessage(safeName, sentMsg);
    if (messageId) {
      receiptStore.set(messageId, {
        message_id: messageId,
        session_name: safeName,
        delivery_status: 'SERVER_ACK',
        delivered_at: null,
        read_at: null,
        updated_at: new Date().toISOString(),
      });
    }

    res.json({
      success: true,
      jid: targetJid,
      matched_phone: check.matched_phone || digits,
      message_id: messageId,
      delivery_status: 'SERVER_ACK',
    });
  } catch (err) {
    console.error(`[WhatsApp Bridge v7] Error sending message on ${safeName}:`, err);
    res.status(500).json({
      success: false,
      code: 'SEND_ERROR',
      error: err?.message || 'Falha ao enviar mensagem pelo WhatsApp.',
    });
  }
});

app.listen(PORT, '0.0.0.0', () => {
  console.log(`[WhatsApp Bridge v7] Listening on 0.0.0.0:${PORT}`);
});
