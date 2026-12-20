#odins connectiont to the brain
import json #converts human text to json data 
import re
import urllib.request 
OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen3:4b-instruct"

#ODIN will talk out loud, so emojis get removed even if the model writes one
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B50\u2B55\uFE0F\u200D]")

#this is goign to take in messages to send
#show is a function that gets each piece of text as soon as the model writes it
def chat(messages, tools = None, show = None): 
    body = {  #<- what ollama needs
        "model": MODEL, 
        "messages" : messages, 
        "stream": True, #send the reply piece by piece
        "keep_alive": "30m", #keep the model loaded so it doesnt have to reload
        "options": {"temperature":0.2}
    }
    if tools: 
        body["tools"] = tools
    data = json.dumps(body).encode()

    req = urllib.request.Request(OLLAMA_URL, data = data, headers = {"Content-Type" : "application/json"})

    with urllib.request.urlopen(req) as resp: 
        reply = {"role": "assistant", "content": ""}
        for line in resp: #each line is one small piece of the reply
            piece = json.loads(line).get("message", {})
            if piece.get("tool_calls"):
                reply.setdefault("tool_calls", []).extend(piece["tool_calls"])
            words = EMOJI.sub("", piece.get("content") or "")
            if words:
                reply["content"] += words
                if show:
                    show(words)
    return reply

#loads the model and has it read the system prompt early, so the first message is faster
def warm_up(messages, tools = None):
    body = {"model": MODEL, "messages": messages, "tools": tools or [], "stream": False,
            "keep_alive": "30m", "options": {"num_predict": 1}} #only write 1 token, we dont need the reply
    req = urllib.request.Request(OLLAMA_URL, data = json.dumps(body).encode(), headers = {"Content-Type" : "application/json"})
    try:
        urllib.request.urlopen(req).read()
    except OSError:
        print("\n(Ollama isn't running. Open another terminal tab and run: ollama serve)")

if __name__ == "__main__":
    messages = [
        {"role": "system", "content": "You are ODIN. Keep answers short."},
        {"role": "user", "content": "hey odin, who are you?"},
    ]
    reply = chat(messages)
    print(reply["content"])