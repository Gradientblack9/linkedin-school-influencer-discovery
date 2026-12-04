"""Project professional context into a local latent semantic embedding space."""

from collections import Counter
from pathlib import Path
import json
import re

import numpy as np


STOP_WORDS = set(
    "a an and are as at be been by for from had has have how i in is it my of on one or our "
    "that the their them these they this to was we were what when which who will with would you your".split()
)


def terms(text):
    return [
        word for word in re.findall(r"[^\W_]+", text.casefold())
        if len(word) > 1 and word not in STOP_WORDS
    ]


class SemanticRanker:
    method = "Local latent semantic embeddings"

    def __init__(self, corpus_path: Path):
        rubric = json.loads(corpus_path.read_text(encoding="utf-8"))
        examples = [example for group in rubric for example in group["examples"]]
        self.vocabulary = {
            word: index for index, word in enumerate(sorted({word for text in examples for word in terms(text)}))
        }
        counts = self.counts(examples)
        self.idf = np.log((1 + len(examples)) / (1 + (counts > 0).sum(axis=0))) + 1
        weighted = self.normalize(np.log1p(counts) * self.idf)
        _, _, right_vectors = np.linalg.svd(weighted, full_matrices=False)
        self.projection = right_vectors[:min(16, len(right_vectors))].T
        self.references = self.embed(examples)
        start = 0
        self.groups = []
        for group in rubric:
            end = start + len(group["examples"])
            self.groups.append((group["label"], slice(start, end)))
            start = end
        self.labels = [label for label, _ in self.groups if label]

    def counts(self, texts):
        matrix = np.zeros((len(texts), len(self.vocabulary)))
        for index, text in enumerate(texts):
            for word, count in Counter(terms(text)).items():
                position = self.vocabulary.get(word)
                if position is not None:
                    matrix[index, position] = count
        return matrix

    @staticmethod
    def normalize(matrix):
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.where(norms > 0, norms, 1)

    def embed(self, texts):
        weighted = self.normalize(np.log1p(self.counts(texts)) * self.idf)
        return self.normalize(weighted @ self.projection)

    def analyze(self, person, engagements):
        professional = " · ".join(filter(None, (person["role"], person["organization"])))
        evidence = [(professional, None, 1.0)] if professional else []
        evidence.extend((text, url, 0.72) for url, comments in engagements.items() for text in comments)
        if not evidence:
            return {
                "relevance_score": 0, "indicators": [], "evidence": "", "evidence_post_url": None,
                "explanation": "No role, organization, or comment text was supplied for assessment.",
            }

        scores = []
        # Keep the embedding matrix bounded on imports with long comment threads.
        for start in range(0, len(evidence), 256):
            batch = evidence[start:start + 256]
            similarities = self.embed([text for text, _, _ in batch]) @ self.references.T
            per_label = np.column_stack([
                similarities[:, columns].max(axis=1) for _, columns in self.groups
            ])
            general = np.maximum(0, per_label[:, -1:])
            weights = np.array([weight for _, _, weight in batch])[:, None]
            scores.append(np.clip(per_label[:, :-1] - 0.62 * general, 0, 1) * weights)
        matches = np.concatenate(scores)
        per_label = matches.max(axis=0)
        best_label = int(np.argmax(per_label))
        best_source = int(np.argmax(matches[:, best_label]))
        strength = float(per_label[best_label])
        score = min(100, round(100 * strength))
        indicators = [self.labels[best_label]] if strength >= 0.35 else []
        text, url, _ = evidence[best_source]
        if indicators:
            source = "Comment text" if url else "Professional context"
            explanation = f"{source} aligns most closely with {indicators[0].lower()}."
        else:
            explanation = "Available context shows limited evidence of school-network relevance."
        return {
            "relevance_score": score,
            "indicators": indicators,
            "explanation": explanation,
            "evidence": text[:320] if strength > 0 else "",
            "evidence_post_url": url if strength > 0 else None,
        }
