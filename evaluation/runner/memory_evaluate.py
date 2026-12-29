"""Run an isolated retrieval benchmark. No production database, labels or provider calls."""

import json
from statistics import mean
from time import perf_counter

from app.memory.embedding import Keyword, MiniLM, model_path

# These synthetic examples never enter the application's reviewed index.
DOCUMENTS = {
    "filter": "Eligible parcels missing downstream. A region filter excludes valid dispatches.",
    "null": "Missing customer addresses. A join produced null values in the destination column.",
    "duplicates": "Repeated shipment identifiers after queue replay. Deduplication was disabled.",
    "currency": "Freight invoice totals wrong because euro amounts carry a dollar currency code.",
    "weight": "Unexpectedly heavy shipments. Pounds were interpreted as kilograms.",
    "schema": "Parser rejected events after a mandatory property was added to the input schema.",
    "freshness": "Dashboard is hours behind. Consumer offset lag delayed warehouse ingestion.",
    "aggregation": "Dashboard totals too high. A grouped sum counted each package price twice.",
    "routing": "Parcels routed to incorrect cities. Destination codes came from the origin field.",
    "database": "Queries time out. PostgreSQL connection pool has no free sessions.",
    "throttle": "Carrier HTTP rate limit reached. Traffic spikes cause 429 responses.",
    "transition": "Delivered parcels show pending. The order status transition ran backwards.",
    "volume": "Dispatch count fell because demand dropped. All intake identifiers reconciled.",
    "credential": "Storage reads denied due to expired service identity credentials.",
    "clock": "Records land in the preceding day. UTC conversion applied the timezone offset twice.",
}

# Three negative controls test whether retrieval abstains on unrelated symptoms.
QUERIES = [
    ("Wrong delivery destination", "routing"),
    ("Several copies of one tracking number appeared after a retry", "duplicates"),
    ("Shipping mass increased by a factor of 2.2", "weight"),
    ("Postal codes are blank after combining tables", "null"),
    ("Older clients omit a newly required field", "schema"),
    ("The report still displays yesterday's data several hours later", "freshness"),
    ("Exchange denomination incorrect for parcel charges", "currency"),
    ("Legitimate consignments absent after geographic eligibility check", "filter"),
    ("Backend cannot obtain a database connection", "database"),
    ("Partner endpoint returns Too Many Requests", "throttle"),
    ("An order moved from completed back to in progress", "transition"),
    ("Quiet shopping season with fewer checkouts and no data loss", "volume"),
    ("Service authentication expired and access was denied", "credential"),
    ("Timezone offset moved midnight shipments into yesterday", "clock"),
    (
        "Duplicated prices inflate the grouped sum, identifiers are unique",
        "aggregation",
    ),
    ("Warehouse ingestion delayed", "freshness"),
    ("Weight measured in pounds instead of kilograms", "weight"),
    ("CPU fan spins too fast", None),
    ("Low battery on the barcode reader", None),
    ("Customer cannot print a PDF label", None),
]
K = 3
THRESHOLD = 0.2


def evaluate(model: Keyword | MiniLM) -> dict:
    docs = {name: model.encode(doc) for name, doc in DOCUMENTS.items()}
    latencies, relevant, controls = [], [], []
    for index, (query, answer) in enumerate(QUERIES):
        start = perf_counter()
        vector = model.encode(query)
        scores = [(model.similarity(vector, value), key) for key, value in docs.items()]
        hits = [
            key for score, key in sorted(scores, reverse=True) if score >= THRESHOLD
        ][:K]
        latencies.append((perf_counter() - start) * 1000)
        if answer is None:
            controls.append(bool(hits))
        else:
            rank = hits.index(answer) + 1 if answer in hits else None
            relevant.append({"index": index, "rank": rank, "hits": hits})
    return {
        "model": model.model,
        "version": model.model_version,
        "recall_at_k": round(mean(r["rank"] is not None for r in relevant), 4),
        "precision_at_k": round(mean((r["rank"] is not None) / K for r in relevant), 4),
        "mrr_at_k": round(mean(1 / r["rank"] if r["rank"] else 0 for r in relevant), 4),
        "incorrect_top_1_rate": round(
            mean(bool(r["hits"]) and r["rank"] != 1 for r in relevant), 4
        ),
        "unrelated_false_match_rate": round(mean(controls), 4),
        "mean_warm_latency_ms": round(mean(latencies), 4),
        "abstentions_on_relevant_queries": sum(not r["hits"] for r in relevant),
        "ranking": relevant,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "k": K,
                "threshold": THRESHOLD,
                "documents": len(DOCUMENTS),
                "queries": len(QUERIES),
                "controls": sum(answer is None for _, answer in QUERIES),
                "semantic": evaluate(MiniLM(model_path())),
                "keyword": evaluate(Keyword()),
            },
            indent=2,
        )
    )
