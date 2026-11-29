"""Compatibility-filtered proposals with explicit abstention, not bind evidence."""
from .retriever import BM25Retriever


class CompatibleRetriever:
    name = 'workspace-compatible-bm25'

    def __init__(self, executor, *, top_k=5, min_score=0.0):
        if type(top_k) is not int or top_k <= 0 or min_score < 0:
            raise ValueError('invalid retrieval bounds')
        self.executor, self.top_k, self.min_score = executor, top_k, min_score
        self.lexical = BM25Retriever(executor.catalog)

    def for_node(self, node, description):
        accepted, rejected = [], []
        # Filter before top-k: an incompatible high rank cannot hide lower matches.
        for row in self.lexical.retrieve(description, limit=None):
            check = self.executor.bind(node, row['id'])
            if check['status'] != 'PASS' or row['score'] <= self.min_score:
                rejected.append({'id': row['id'], 'status': check['status'], 'reason': check['reason']})
            else:
                accepted.append(dict(row, lifecycle='Retrieved', compatibility='PASS',
                                     compatibility_scope='operator-approved-component-only'))
        selected = accepted[:self.top_k]
        return selected, dict(retrieval_top_k=self.top_k, eligible=len(accepted),
                              returned=len(selected), abstained=not selected,
                              reason='no compatible supported match' if not selected else 'component proposals only',
                              rejected=rejected, best_of_n=None)
