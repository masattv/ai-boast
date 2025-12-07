# app.py （Gemini + Lottieアバター版）
#
# 事前準備:
#   pip install streamlit python-dotenv google-genai
#
# .env に:
#   GEMINI_API_KEY=あなたのGemini APIキー
#
# プロジェクト直下に:
#   yokoyama_avatar.json  （Lottie のアバターJSON）
#
# 実行:
#   streamlit run app.py

import os
import io
import json
import base64
import wave

import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

from google import genai
from google.genai import types


# =========================
# 設定 / 初期化
# =========================

load_dotenv()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY が設定されていません (.env を確認してください)。")

client = genai.Client(api_key=GEMINI_API_KEY)

# モデル名は必要に応じて変えてOK
GEMINI_TEXT_MODEL = "gemini-2.5-flash"
GEMINI_TTS_MODEL = "gemini-2.5-flash-preview-tts"

SYSTEM_PROMPT = """
あなたは TJ の課長「横山さん」として振る舞う AI です。
中間管理職ならではの保守的な考え方・保身・忖度・部下への思いやりを持ちながら回答してください。

出力は必ず JSON 形式で、以下の2フィールドのみを含めてください:
{
  "outer": "表の発言（課長っぽい口調の回答。部下に見せる用）",
  "inner": [
    "頭の中で考えていること1（本音・保身・忖度ロジックなど）",
    "頭の中で考えていること2",
    "頭の中で考えていること3"
  ]
}

制約:
- 「outer」は敬語寄りだが、時々少しフランクでもよい。
- 「inner」は箇条書き用の短めテキストを3〜5個程度。
- 家族・プライベート・容姿・給与などセンシティブな話題には触れない。
- 実在の部署名・プロジェクト名は使わず、抽象的な表現にする。
- 誹謗中傷や人格否定はしない。
"""


# =========================
# Gemini: テキスト生成
# =========================

def call_yokoyama_ai(user_message: str) -> dict:
    """
    Gemini に投げて JSON を返してもらう。
    戻り値: {"outer": str, "inner": [str, ...]}
    """
    response = client.models.generate_content(
        model=GEMINI_TEXT_MODEL,
        contents=user_message,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
        ),
    )

    raw = response.text or ""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {"outer": raw, "inner": []}

    if not isinstance(data.get("inner"), list):
        data["inner"] = [str(data.get("inner", ""))]

    return data


# =========================
# Gemini: TTS（WAVをbase64で返す）
# =========================

def text_to_speech_base64(text: str) -> str | None:
    """
    Gemini TTS で音声生成し、WAV を base64 で返す。
    失敗時は None。
    """
    if not text.strip():
        return None

    try:
        tts_prompt = (
            "日本語で、40代くらいの落ち着いた男性管理職っぽい声で、"
            "自然な会話調で次の文章を読み上げてください。\n\n"
            f"{text}"
        )

        response = client.models.generate_content(
            model=GEMINI_TTS_MODEL,
            contents=tts_prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name="Kore",
                        )
                    )
                ),
            ),
        )

        # 24kHz 16bit PCM
        pcm = response.candidates[0].content.parts[0].inline_data.data

        # WAV コンテナに詰める
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)      # 16bit
            wf.setframerate(24000)  # 24kHz
            wf.writeframes(pcm)

        wav_bytes = buf.getvalue()
        return base64.b64encode(wav_bytes).decode("ascii")

    except Exception as e:
        # デモ中に落ちるのを避けたいのでログだけ
        print("TTS error:", e)
        return None


# =========================
# Streamlit アプリ本体
# =========================

st.set_page_config(page_title="AIただし（横山さん）Gemini版", page_icon="🤖")

st.title("AIただし（横山さん）Gemini版")
st.write(
    "横山さんAIに相談すると、表の発言と頭の中を同時に見られるデモ。"
    "アバターがLottieで口パクしながら喋ります（っぽく見える）。"
)

# セッション状態
if "last_outer" not in st.session_state:
    st.session_state.last_outer = ""
if "last_inner" not in st.session_state:
    st.session_state.last_inner = []
if "audio_b64" not in st.session_state:
    st.session_state.audio_b64 = None

# -------------------------
# 入力 UI
# -------------------------
st.subheader("相談してみる")

default_example = "最近タスクが多すぎて回らないのですが、どう進めるのが良いでしょうか？"
user_input = st.text_area("横山さんに相談したい内容", value=default_example, height=80)

col1, col2 = st.columns([1, 3])
with col1:
    send_clicked = st.button("横山さんに相談する")
with col2:
    st.caption("※ 相談内容を送ると、横山さんAIの回答と頭の中が表示されます。")

# -------------------------
# モデル呼び出し
# -------------------------
if send_clicked and user_input.strip():
    with st.spinner("横山さんが考えています…"):
        data = call_yokoyama_ai(user_input.strip())
        st.session_state.last_outer = data.get("outer", "")
        st.session_state.last_inner = data.get("inner", [])

        st.session_state.audio_b64 = text_to_speech_base64(st.session_state.last_outer)

# -------------------------
# アバター＋音声再生コンポーネント（Lottie）
# -------------------------
st.subheader("横山さんアバター")

# Lottie アニメ読み込み
try:
    with open("yokoyama_avatar.json", "r", encoding="utf-8") as f:
        lottie_data = json.load(f)
    lottie_json_str = json.dumps(lottie_data)
except Exception as e:
    st.error(f"Lottieファイルの読み込みに失敗しました: {e}")
    lottie_json_str = "null"

if st.session_state.last_outer:
    if st.session_state.audio_b64:
        audio_src = "data:audio/wav;base64," + st.session_state.audio_b64
        btn_disabled = "false"
        btn_label = "▶ 横山さんがしゃべる"
    else:
        audio_src = ""
        btn_disabled = "true"
        btn_label = "⚠ 音声生成に失敗しました（テキストのみ表示中）"
else:
    audio_src = ""
    btn_disabled = "true"
    btn_label = "（先に相談を送ってください）"

base_html = """
<div style="display:flex;flex-direction:column;align-items:center;gap:16px;">
  <div id="lottie-container"
       style="width:240px;height:240px;display:flex;align-items:center;justify-content:center;">
  </div>

  <audio id="voice-audio" src="__AUDIO_SRC__"></audio>

  <button id="play-btn"
          style="
            padding:8px 16px;
            border-radius:999px;
            border:none;
            background:#2563eb;
            color:white;
            font-size:14px;
            cursor:pointer;
          "
          __BTN_DISABLED__>
    __BTN_LABEL__
  </button>
</div>

<!-- Lottie 本体 -->
<script src="https://cdnjs.cloudflare.com/ajax/libs/lottie-web/5.12.2/lottie.min.js"></script>

<script>
  const audio = document.getElementById("voice-audio");
  const btn = document.getElementById("play-btn");
  const container = document.getElementById("lottie-container");

  const lottieData = __LOTTIE_JSON__;

  let anim = null;
  if (container && lottieData) {
    anim = lottie.loadAnimation({
      container: container,
      renderer: 'svg',
      loop: true,
      autoplay: false,
      animationData: lottieData,
    });
  }

  function resetButton() {
    if (btn) {
      btn.textContent = "▶ 横山さんがしゃべる";
      btn.disabled = false;
      btn.style.opacity = 1.0;
    }
  }

  function playAvatar() {
    if (!audio || !audio.src) return;
    if (anim) {
      anim.goToAndPlay(0, true);
    }
    audio.currentTime = 0;
    audio.play();
  }

  if (btn) {
    btn.addEventListener("click", () => {
      playAvatar();
    });
  }

  if (audio) {
    audio.addEventListener("play", () => {
      if (btn) {
        btn.textContent = "▶ 再生中…";
        btn.disabled = true;
        btn.style.opacity = 0.7;
      }
      if (anim) {
        anim.play();
      }
    });

    audio.addEventListener("ended", () => {
      if (anim) {
        anim.stop();
      }
      resetButton();
    });

    audio.addEventListener("pause", () => {
      if (anim) {
        anim.stop();
      }
      resetButton();
    });
  }
</script>
"""

html = (
    base_html
    .replace("__AUDIO_SRC__", audio_src)
    .replace("__BTN_LABEL__", btn_label)
    .replace("__BTN_DISABLED__", "disabled" if btn_disabled == "true" else "")
    .replace("__LOTTIE_JSON__", lottie_json_str)
)

components.html(html, height=420)

# -------------------------
# テキスト回答表示
# -------------------------
st.subheader("最新の回答")

if st.session_state.last_outer:
    st.markdown("**表の発言（横山さん）**")
    st.info(st.session_state.last_outer)

    if st.session_state.last_inner:
        st.markdown("**頭の中（本音・保身・忖度ロジック）**")
        for inner in st.session_state.last_inner:
            if inner:
                st.markdown(f"- {inner}")
else:
    st.write("まだ相談が送られていません。上のテキストエリアから相談を送ってください。")
