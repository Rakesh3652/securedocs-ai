# llm.py
# Job of this file: send a prompt to the LLM on Groq and return its answer text.
# Every other file calls chat() and never needs to know which LLM company we use.

import os                       # read environment variables
from dotenv import load_dotenv  # reads the .env file
from groq import Groq           # Groq's client class (the "phone" we use to call their API)

load_dotenv()   # open .env and load GROQ_API_KEY and GROQ_MODEL into environment variables

API_KEY = os.getenv("GROQ_API_KEY")                     # read the key; None if missing
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")   # read the model; use this default if missing

# Fail early with a clear message, instead of a confusing error later.
if not API_KEY:
    raise RuntimeError("GROQ_API_KEY is missing. Add it to backend/.env")

_client = Groq(api_key=API_KEY)   # create ONE client and reuse it for every question


def chat(system_prompt: str, user_prompt: str, temperature: float = 0.2,
         model: str | None = None) -> str:
    """Send the system prompt + user prompt to the LLM and return the answer text.
    model: use a specific model for this call (e.g. a stronger judge). None = the default MODEL."""

    response = _client.chat.completions.create(
        model=model or MODEL,           # NEW: "model or MODEL" = use model if given, otherwise MODEL
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_completion_tokens=4096,   # was 2048: reasoning models use part of this budget for "thinking"
    )
    return response.choices[0].message.content

def chat_stream(system_prompt: str, user_prompt: str, temperature: float = 0.2):
    """Like chat(), but YIELDS the answer in small pieces as the LLM writes it."""

    stream = _client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
                max_completion_tokens=4096,   # was 2048: reasoning models use part of this budget for "thinking"
        stream=True,   # NEW: send the answer in pieces instead of all at once
    )

    for chunk in stream:              # each "chunk" here is one small piece from Groq (not our document chunks!)
        if not chunk.choices:         # some pieces carry only usage info, with no text; skip them
            continue
        text = chunk.choices[0].delta.content   # "delta" = the NEW text in this piece only
        if text:                      # the first and last pieces can be empty
            yield text                # hand this piece to whoever is looping over chat_stream()