#!/usr/bin/env python3
"""Unit & regression tests for TeXPad v4.0 read-only calibrated AI-writing diagnostic."""
import os
import sys
import unittest

# Allow testing either scratch or installed texpad dir via sys.path[0]
if os.environ.get("TEXPAD_TEST_DIR"):
    sys.path.insert(0, os.environ["TEXPAD_TEST_DIR"])
else:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import strict_ai_detector as sad  # noqa: E402

LATEX = r"""
\documentclass{article}
\author{\color{iitgnavy}Arpan Nishu\textsuperscript{1}\\[6pt] Department of Biosciences, corresponding author's mail: a@b.edu}
\begin{document}
\begin{IEEEkeywords}
rheumatoid arthritis, disease activity score, coalition attribution, machine learning.
\end{IEEEkeywords}
\section{Methods}
\IEEEPARstart{T}{he} disease activity score was computed as $DAS28 = 0.56\sqrt{TJC} + 0.28\sqrt{SJC} + 0.70\ln(ESR)$ \cite{prevoo1995}.
We recruited 142 patients (mean age 51.3 years) and measured erythrocyte sedimentation rate in mm/h, see Fig.~\ref{fig:a}.
\begin{equation}
  y = \beta_0 + \beta_1 x + \varepsilon \label{eq:lin}
\end{equation}
where $\beta_0$ is the intercept. Table~\ref{tab:x} lists the cohort; values are given as 12.5\,\% and 3.2 mm.
\begin{table}[h]\begin{tabular}{|c|c|}\hline a & b \\ \hline\end{tabular}\caption{Cohort}\label{tab:x}\end{table}
\begin{figure}\includegraphics{x.png}\caption{A figure about moreover and furthermore and pivotal role}\end{figure}
\end{document}
"""

HUMANISH = (
    "I tried the obvious fix first and it did not work. The parser kept choking on nested braces, so I gave up on regexes "
    "and wrote a small state machine instead. That took an afternoon. It is ugly, yet it handles every file in the archive, "
    "including three that broke the old tool. Why did the old tool fail? Mostly because it assumed one command per line, "
    "which nobody does. Some authors put five macros on a line; others split one argument across four lines.\n\n"
    "Anyway, the new version is slower by ten percent. I can live with that. If someone wants speed they can port it "
    "to C, though I doubt anyone will bother, and disk access is the real bottleneck. Next week I will look at the "
    "bibliography parser, which has its own quirks. The old script silently dropped entries with accented surnames whenever "
    "a field spanned two lines. Fixing that means rewriting the tokenizer too, which is tedious, but at least the tests "
    "are already written and fail loudly when a key goes missing."
)

AIISH = (
    "Moreover, the proposed framework plays a pivotal role in enhancing the robustness of clinical decision-making. "
    "Furthermore, it seamlessly integrates heterogeneous data sources, ensuring comprehensive coverage of patient outcomes. "
    "Additionally, the approach leverages advanced machine learning techniques, fostering innovation across the healthcare landscape. "
    "Notably, these findings underscore the importance of interdisciplinary collaboration, paving the way for future research.\n\n"
    "Consequently, the framework offers a promising avenue for improving efficiency, accuracy, and scalability in practice. "
    "Overall, this study provides valuable insights into the intricate interplay between technology, diagnostics, and clinical care. "
    "By leveraging structured clinical workflows, the system enables reliable triage across diverse hospital environments. "
    "Ultimately, it lays the groundwork for a more holistic, data-driven, and patient-centered healthcare ecosystem.\n\n"
    "In addition, longitudinal evaluation demonstrates the potential of automated monitoring to support clinicians, nurses, and patients. "
    "By combining real-time telemetry with interpretable analytics, the architecture bridges the gap between laboratory validation and bedside deployment, "
    "ensuring seamless integration across primary, secondary, and tertiary care centers."
)


class TestMasking(unittest.TestCase):
    def test_math_cites_refs_numbers_floats_metadata_masked(self):
        paras = sad.mask_text(LATEX)
        joined = " ".join(paras)
        self.assertNotIn("\\cite", joined)
        self.assertNotIn("prevoo", joined)
        self.assertNotIn("beta", joined)
        self.assertNotIn("142", joined)
        self.assertNotIn("tabular", joined)
        self.assertNotIn("moreover", joined.lower())
        self.assertNotIn("pivotal", joined.lower())
        self.assertNotIn("iitgnavy", joined)
        self.assertNotIn("IEEEkeywords", joined)
        self.assertIn("The disease activity score", joined)
        self.assertIn("XMATH", joined)
        self.assertIn("XREF", joined)
        self.assertIn("NUM", joined)

    def test_number_invariance(self):
        a = HUMANISH.replace("ten percent", "10%")
        b = HUMANISH.replace("ten percent", "37.25%")
        fa, _ = sad.passage_features(sad.mask_text(a))
        fb, _ = sad.passage_features(sad.mask_text(b))
        self.assertEqual(fa, fb)


class TestCalibratedScoring(unittest.TestCase):
    def test_insufficient_text(self):
        r = sad.run_strict_readonly_forensics("Short note with only a few words here. Nothing else at all.", with_lm=False)
        self.assertEqual(r["status"], "insufficient_text")
        self.assertIsNone(r["calibrated_prob"])
        self.assertIn("NOT proof", r["disclaimer"])
        self.assertIn("Insufficient text", r["explanations"]["summary"])

    def test_legacy_and_new_keys(self):
        r = sad.run_strict_readonly_forensics(HUMANISH + "\n\n" + AIISH, with_lm=False)
        for k in (
            "strict_ai_estimate_pct", "weighted_mean_ai_prob_pct", "paragraphs", "ryne_metrics", "paragraph_count",
            "calibrated_prob", "ci_low", "ci_high", "explanations", "benchmark", "disclaimer", "lm_metrics",
        ):
            self.assertIn(k, r)
        rm = r["ryne_metrics"]
        for k in ("consensus_human_pct", "consensus_ai_risk_pct", "detector_profiles", "perplexity_score", "burstiness_cv", "yules_k"):
            self.assertIn(k, rm)
        self.assertEqual(set(rm["detector_profiles"]), {"turnitin_style", "gptzero_style", "originality_style", "copyleaks_style", "zerogpt_style"})
        for p in r["paragraphs"]:
            for k in ("paragraph_index", "sentences", "words", "cv", "adj_step_ratio", "ai_likelihood_pct", "flagged", "explanations", "preview"):
                self.assertIn(k, p)

    @unittest.skipUnless(sad.load_model(), "model JSON not present")
    def test_ordering_band_and_explanations(self):
        rh = sad.score_document(sad.mask_text(HUMANISH))
        ra = sad.score_document(sad.mask_text(AIISH))
        self.assertEqual(ra["status"], "ok")
        self.assertGreater(ra["calibrated_prob"], 0.70)
        self.assertLess(rh["calibrated_prob"], 0.45)
        self.assertGreater(ra["calibrated_prob"], rh["calibrated_prob"] + 0.35)
        self.assertLessEqual(ra["ci_low"], ra["calibrated_prob"])
        self.assertGreaterEqual(ra["ci_high"], ra["calibrated_prob"])
        ex = sad.explain(ra, level="doc")
        self.assertTrue(ex["ai_leaning"])
        self.assertTrue(all(isinstance(e["text"], str) and e["text"] for e in ex["ai_leaning"]))

    @unittest.skipUnless(sad.load_model(), "model JSON not present")
    def test_windowed_long_document_stability(self):
        # Repeating a human passage 10x (~1,600 words) must NOT drift upward!
        r1 = sad.score_document(sad.mask_text(HUMANISH))
        r10 = sad.score_document(sad.mask_text("\n\n".join([HUMANISH] * 10)))
        self.assertGreater(len(r10.get("windows", [])), 3)
        self.assertAlmostEqual(r1["calibrated_prob"], r10["calibrated_prob"], delta=0.12)

    @unittest.skipUnless(sad.load_model(), "model JSON not present")
    def test_sentence_sequence(self):
        sents = [s for p in sad.mask_text(AIISH) for s in sad.split_sentences(p)]
        out = sad.score_sentence_sequence(sents)
        self.assertEqual(len(out), len(sents))
        self.assertTrue(any(o["reasons"] for o in out))

    def test_strictly_readonly(self):
        src = LATEX + "\n" + AIISH
        before = str(src)
        sad.run_strict_readonly_forensics(src, with_lm=False)
        self.assertEqual(src, before)

    def test_lm_skips_gracefully_offline(self):
        r = sad.optional_lm_metrics(AIISH)
        self.assertIn("available", r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
