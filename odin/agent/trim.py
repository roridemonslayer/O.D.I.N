import json

# The model can only hold so much at once: its instructions, the tools, the chat and its reply all share it.
# When a long chat fills it up, replies stop mid-sentence. So before that happens, the oldest messages go.

CONTEXT = 4096  # how many tokens (pieces of words) the model holds
FOR_REPLY = 600  # always kept free, so there's room to answer


def tokens(thing):
    """About how many tokens this is. Guesses a little high on purpose, because running out is worse."""
    text = thing if isinstance(thing, str) else json.dumps(thing, ensure_ascii=False)
    return int(len(text) / 3.5) + 5


def trim(messages, tools):
    """Forget the oldest part of the chat if it's nearly full. Never touches the instructions or what Rori just said."""
    room = CONTEXT - FOR_REPLY - tokens(messages[0]) - tokens(tools)
    if sum(map(tokens, messages[1:])) <= room:
        return
    # each part starts when Rori speaks, so a tool's result always leaves together with the question it answered
    starts = [i for i, message in enumerate(messages) if message["role"] == "user"]
    # go down to about half, so this doesn't have to happen again on every message
    keep = next((i for i in starts if sum(map(tokens, messages[i:])) <= room // 2), starts[-1])
    del messages[1:keep]
