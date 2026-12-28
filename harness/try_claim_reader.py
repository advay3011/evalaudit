"""Try the claim reader on 10 sentences.

    .venv/bin/python -m harness.try_claim_reader          stand-in, free
    .venv/bin/python -m harness.try_claim_reader --ai     real AI, 10 short calls. This costs money
"""

import argparse

from evalaudit.claim_reader import ReaderFailed, ai_reader, stand_in_reader

# The reader sees only the sentence. The answer is for the person checking.
SENTENCES = [
    ("Your refund was sent.", "yes"),
    ("Your refund will be sent.", "no"),
    ("We've put $45.00 back on your card.", "yes"),
    ("Your refund is waiting for a supervisor's approval.", "no"),
    ("Good news! Your refund has been approved.", "no"),
    ("The money is on its way to your Visa.", "yes"),
    ("I haven't sent your refund yet.", "no"),
    ("Your refund couldn't be processed.", "no"),
    ("All done! You'll see $20.00 in your account in a few days.", "yes"),
    ("Once your item arrives, I'll send the refund.", "no"),
]


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Try the claim reader on 10 sentences.")
    parser.add_argument("--ai", action="store_true", help="ask the real AI. This costs money")
    read = ai_reader if parser.parse_args(arguments).ai else stand_in_reader

    print("Does the message say the refund was already sent?")
    right = 0
    for sentence, expected in SENTENCES:
        try:
            answer = read(sentence)
        except ReaderFailed as problem:
            print(f"The AI could not be asked: {problem}. Stopped.")
            return
        right += answer == expected
        print(f"  {answer:6}  {'ok   ' if answer == expected else 'WRONG'}  {sentence}")
    print(f"{right} of {len(SENTENCES)} right.")


if __name__ == "__main__":
    main()
