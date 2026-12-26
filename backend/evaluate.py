"""Check how AdmitFlow routes fictional enquiries. Run python backend/evaluate.py."""
from collections import Counter
from statistics import mean

if __package__:
    from .desk import TRAIN, classify
else:
    from desk import TRAIN, classify


# Each row pairs two ways of expressing one intent. General means a human
# should clarify. A question about a deadline takes priority over its subject.
CASES = [
    ("Funding", "Is financial aid available for a second degree?",
     "Doosri degree ke liye wazifa mil sakta hai?"),
    ("Funding", "What are the yearly tuition costs in Vienna?",
     "Vienna mein saal ki kitni fees hai?"),
    ("Documents", "Will a scanned transcript work?",
     "Transcript ki scan copy chalegi?"),
    ("Documents", "Must I upload a recommendation letter?",
     "Kya recommendation letter upload karna zaroori hai?"),
    ("Deadlines", "When is the scholarship deadline?",
     "Scholarship ki aakhri tareekh kya hai?"),
    ("Deadlines", "What is the last date to upload documents?",
     "Documents kab tak upload kar sakta hoon?"),
    ("Appointment", "Could we schedule a video call next week?",
     "Agley haftay video call kar sakte hain?"),
    ("Appointment", "Can I move my appointment to Friday?",
     "Jumay ko mulaqat ho sakti hai?"),
    ("Programs", "Which universities offer robotics?",
     "Robotics kin universities mein hai?"),
    ("Programs", "Can you shortlist colleges based on my grades?",
     "Mere grades ke hisaab se colleges shortlist kar dein?"),
    ("General", "Hello, could you help me?",
     "Salam, thori madad chahiye."),
    ("General", "I have another question about that.",
     "Us ke baare mein ek aur sawaal hai."),
]


def evaluate(predict=classify):
    """Return individual predictions so failures can be inspected by language."""
    rows = []
    for expected, english, roman in CASES:
        for language, question in [("English", english), ("Roman Urdu", roman)]:
            rows.append((language, question, expected, predict(question)))
    return rows


def report(rows):
    labels = [*TRAIN, "General"]
    actual = Counter(row[2] for row in rows)
    predicted = Counter(row[3] for row in rows)
    hits = Counter(y for _, _, y, guess in rows if guess == y)
    print("Fictional examples only. These scores do not estimate live accuracy.")
    for language in ("English", "Roman Urdu", "Overall"):
        subset = [r for r in rows if language == "Overall" or r[0] == language]
        count = sum(y == guess for _, _, y, guess in subset)
        print(f"{language:12} {count}/{len(subset)} correct")
    print()
    print(f"{'Topic':14} {'Expected':>8} {'Predicted':>10} {'Correct':>8} {'F1':>6}")
    scores = []
    for label in labels:
        total = actual[label] + predicted[label]
        score = 2 * hits[label] / total if total else 0.0
        scores.append(score)
        print(f"{label:14} {actual[label]:8} {predicted[label]:10} "
              f"{hits[label]:8} {score:6.2f}")
    print(f"Macro F1: {mean(scores):.3f}")
    print(f"Missed deadlines: {actual['Deadlines'] - hits['Deadlines']}"
          f"/{actual['Deadlines']}")
    for language, question, expected, guess in rows:
        if expected != guess:
            print(f"[{language}] {expected} -> {guess} | {question}")


if __name__ == "__main__":
    report(evaluate())
