import streamlit as st
import json
import asyncio
import edge_tts
import genanki
import tempfile
import hashlib
import uuid
import os

st.title("📚 英単語 Anki デッキ作成ツール")

st.write(
"""
AIで作ったJSONから 音声付きAnkiデッキ(.apkg) を作成します。

### 使い方
1. 下のプロンプトをChatGPTなどに貼る  
2. 単語を入力してJSONを作る  
3. JSONを貼る  
4. apkg作成ボタンを押す
"""
)

prompt = """
以下の要件に従って、私が学習したい英単語リストから暗記カード用のJSONデータを生成してください。

学習したい単語
・ここに覚えたい単語をカンマ区切りで入力

出力要件
・JSONのみ出力
・以下のキーを必ず含める

word
word_meaning
example_sentence
example_meaning
"""

st.subheader("STEP1 AI用プロンプト")
st.code(prompt)

st.subheader("STEP2 デッキ設定")
deck_name = st.text_input("デッキ名", value="My English Deck")

st.subheader("STEP3 JSON貼り付け")
json_input = st.text_area("JSONデータ", height=300)

async def generate_audio(text, voice, path):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(path)

async def create_audio_files(words, tmpdir):

    tasks = []
    files = []

    for w in words:

        uid = str(uuid.uuid4())

        word_file = f"{uid}_word.mp3"
        example_file = f"{uid}_example.mp3"
        meaning_file = f"{uid}_meaning.mp3"

        word_path = os.path.join(tmpdir, word_file)
        example_path = os.path.join(tmpdir, example_file)
        meaning_path = os.path.join(tmpdir, meaning_file)

        tasks.append(generate_audio(w["word"], "en-US-AriaNeural", word_path))
        tasks.append(generate_audio(w["example_sentence"], "en-US-AriaNeural", example_path))
        tasks.append(generate_audio(w["word_meaning"], "ja-JP-NanamiNeural", meaning_path))

        w["audio"] = {
            "word": word_file,
            "example": example_file,
            "meaning": meaning_file
        }

        files.extend([word_path, example_path, meaning_path])

    await asyncio.gather(*tasks)

    return files

def create_model():

    return genanki.Model(
        1607392319,
        "EnglishWordModel",
        fields=[
            {"name": "Word"},
            {"name": "WordMeaning"},
            {"name": "ExampleSentence"},
            {"name": "ExampleMeaning"},
            {"name": "WordAudio"},
            {"name": "ExampleAudio"},
            {"name": "WordMeaningAudio"},
        ],
        templates=[{
            "name": "Card 1",
            "qfmt": """
<div class="card-container">
<div class="word">{{Word}}</div>
<div>{{WordAudio}}</div>

<hr>

<div class="example-text">{{ExampleSentence}}</div>
<div>{{ExampleAudio}}</div>
</div>
""",
            "afmt": """
{{FrontSide}}

<hr>

<div class="word-meaning">{{WordMeaning}}</div>
<div>{{WordMeaningAudio}}</div>

<br>

<div>{{ExampleMeaning}}</div>
"""
        }],
        css="""
.card {
 font-family: Arial;
 text-align:center;
}

.word{
 font-size:40px;
 font-weight:bold;
}

.example-text{
 font-style:italic;
 font-size:20px;
}

.word-meaning{
 font-size:28px;
 color:red;
}
"""
    )

def deck_id_from_name(name):

    h = hashlib.sha256(name.encode()).hexdigest()

    return int(h[:10], 16)

def create_apkg(words, deck_name):

    with tempfile.TemporaryDirectory() as tmpdir:

        media_files = asyncio.run(create_audio_files(words, tmpdir))

        model = create_model()

        deck = genanki.Deck(
            deck_id_from_name(deck_name),
            deck_name
        )

        for w in words:

            note = genanki.Note(
                model=model,
                fields=[
                    w["word"],
                    w["word_meaning"],
                    w["example_sentence"],
                    w["example_meaning"],
                    f"[sound:{w['audio']['word']}]",
                    f"[sound:{w['audio']['example']}]",
                    f"[sound:{w['audio']['meaning']}]",
                ]
            )

            deck.add_note(note)

        apkg_path = os.path.join(tmpdir, "deck.apkg")

        genanki.Package(
            deck,
            media_files=media_files
        ).write_to_file(apkg_path)

        with open(apkg_path, "rb") as f:
            return f.read()

if st.button("apkgを作成する"):

    try:

        words = json.loads(json_input)

        with st.spinner("音声生成 & パッケージ作成中..."):

            apkg = create_apkg(words, deck_name)

        st.success("作成完了")

        st.download_button(
            "ダウンロード",
            data=apkg,
            file_name="anki_deck.apkg",
            mime="application/octet-stream"
        )

    except Exception as e:

        st.error("エラー: " + str(e))
