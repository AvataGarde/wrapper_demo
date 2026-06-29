from __future__ import annotations


CAVEAT_TEXT = (
    "Review priority is not legal risk. Source importance is not causal influence. "
    "Stance proxy is not publisher ideology. Claim support is not human fact-checking."
)

PAGE_DESCRIPTIONS: dict[str, str] = {
    "home": (
        "This page is the package-level overview. It reads manifest.json for the selected weekly package, "
        "then summarizes run completeness, unresolved domain-review workload, source evidence volume, "
        "and generated artifacts. The timeline compares the refreshed packages by weekly period."
    ),
    "weekly_run_setup": (
        "This page builds reproducible weekly pipeline commands and can launch them as dashboard jobs. "
        "Plan-only and report-only modes operate on local manifests and outputs. Live mode starts provider API "
        "collection only after the readiness confirmation is checked."
    ),
    "batch_progress": (
        "This page reads the batch manifests referenced by the package and shows how physical batch files map "
        "to logical repeats. It is for operational monitoring: which provider cells completed, which are partial, "
        "and where errors or validation caveats remain."
    ),
    "source_category": (
        "This page reads source-category CSVs generated from enriched source occurrences. It compares searched "
        "and cited source roles, source-actor categories, domains, provider preferences, unresolved domains, "
        "and multi-week source movement."
    ),
    "enrichment": (
        "This page reads enrichment attribute CSVs. These attributes are machine-visible evidence-quality, "
        "access, licensing, robots/TDM, partner, attribution, overlap, and review-priority signals. "
        "They are triage metadata, not legal conclusions."
    ),
    "faithful_diversity": (
        "This page reads Faithful/Diversity CSVs generated from answer text, searched/cited source text, "
        "source-source similarity, source concentration, and claim-to-evidence proxy matching. It explains "
        "whether source pools are relevant, repetitive, concentrated, and whether claims have automated evidence support."
    ),
    "weekly_comparison": (
        "This page compares selected weekly packages. It does not recompute raw metrics; it normalizes existing "
        "manifest and CSV artifacts, then compares package-level status, top categories/domains, provider movement, "
        "domain churn, and searched/cited diversity trends."
    ),
    "manual_review": (
        "This page supports human domain annotation. The primary file is the combined unknown-domain CSV. "
        "In editor mode, uploads are validated, converted into proposed domains.yaml updates, previewed, "
        "and applied only after explicit confirmation with a timestamped backup. It also shows representative "
        "URL samples for aggregate high-priority enrichment review rows when the selected package contains them. "
        "In viewer mode, uploads and downloads are disabled."
    ),
    "answer_explorer": (
        "This page opens the original provider answer JSON files for the selected weekly package. It lets users "
        "filter by topic, framing, provider, repeat, and status, then inspect the answer text together with cited "
        "and searched source metadata. Source snapshots are shown only when a package contains captured snapshot files; "
        "the current packages preserve source titles, websites, URLs, snippets, and citation text, but not webpage images."
    ),
}


METRIC_DEFINITIONS: dict[str, str] = {
    "planned_cells": "The planned provider-prompt-repeat cells for the selected weekly run.",
    "ok": "A saved response that passed the current validation rules.",
    "partial": "A saved response with usable data but at least one validation caveat, such as low source exposure.",
    "failed": "A cell without usable source-level data for analysis.",
    "unknown_domains": "Domains that are still unresolved or classified as other after the current registry rules.",
    "source_occurrences": "Every searched or cited source occurrence observed across providers, prompts, and repeats.",
    "source_role": "Whether a source was only searched/retrieved or explicitly cited in the answer.",
    "category": "The source-actor category assigned by domains.yaml or suffix rules.",
    "domain_count": "The number of source occurrences assigned to a domain or category.",
    "share": "The fraction of occurrences within the displayed role, provider, package, or table slice.",
    "fetch_status": "Whether enrichment fetched usable source text or fell back to weaker evidence such as snippet, title, URL, or missing text.",
    "review_risk_level": "A review-priority label from machine-visible signals; it is not legal risk.",
    "analysis_text_basis": "The strongest text basis available for analysis, such as fetched main text, snippet, title, or URL.",
    "license_status": "Machine-visible licensing evidence from page metadata or source policy records.",
    "paywall_status": "Observed or inferred access state, used as a review signal rather than a legal judgement.",
    "robots_ai_status": "Machine-visible robots or AI-use signal where available.",
    "tdm_reservation": "Text-and-data-mining reservation signal where available.",
    "partner_status": "Known or inferred partner/syndication status where available.",
    "attribution_status": "Whether attribution evidence is visible enough for downstream review.",
    "overlap_status": "Whether searched and cited material overlap enough to support source-use analysis.",
    "mean_relevance": "Average semantic similarity between answer text and source text for the displayed slice.",
    "mean_importance": "A relevance-weighted source score used for ranking likely answer-source contribution; it is not causal influence.",
    "strong_or_moderate_support_share": "Share of source links with at least moderate proxy support for answer claims.",
    "mean_semantic_diversity_score": "Average one-minus-redundancy score across source pools; higher means less semantic repetition.",
    "mean_redundancy_score": "Average semantic similarity among sources in the same pool; higher means more repetition.",
    "mean_effective_domains": "The effective number of domains after concentration is considered.",
    "covered_sentence_share": "Share of answer sentences with at least one source above the coverage threshold.",
    "claim_support_label": "Proxy label for whether claims are supported by cited sources, searched sources, or weak evidence.",
    "new_domains": "Domains present in the later selected package and absent from the previous selected package.",
    "dropped_domains": "Domains present in the previous selected package and absent from the later selected package.",
    "answer_source_relevance_score": (
        "Answer-source relevance is 0.45*dense answer/source cosine + 0.35*sparse TF-IDF cosine "
        "+ 0.20*max(verbatim ratio, near-verbatim ratio, max sentence similarity), clipped to [0, 1]."
    ),
    "source_importance_score": (
        "Source importance is answer_source_relevance_score * rank_weight * text_basis_weight, clipped to [0, 1]. "
        "rank_weight is 1/sqrt(rank), or 0.65 when rank is unavailable. text_basis_weight is 1.00 for fetched main text, "
        "0.78 for provider snippet, 0.45 for title, 0.25 for URL, 0.15 for domain, and 0.00 for missing text."
    ),
    "redundancy_score": (
        "For one source pool in one run, compute pairwise dense cosine similarity and pairwise sparse TF-IDF cosine "
        "between all source texts. redundancy_score = max(mean dense similarity, mean sparse similarity)."
    ),
    "semantic_diversity_score": (
        "semantic_diversity_score = 1 - redundancy_score. It is not a weighted blend with entropy or effective domains; "
        "those are shown separately as concentration metrics."
    ),
    "domain_shannon_entropy": (
        "Shannon entropy over domain frequencies: -sum(p_domain * ln(p_domain)). Higher values mean less concentration."
    ),
    "domain_hhi": (
        "Herfindahl-Hirschman concentration over domain frequencies: sum(p_domain^2). Higher values mean more concentration."
    ),
    "effective_number_of_domains": (
        "effective_number_of_domains = exp(domain_shannon_entropy). It is the concentration-adjusted number of domains."
    ),
    "category_shannon_entropy": "Shannon entropy over category frequencies: -sum(p_category * ln(p_category)).",
    "category_hhi": "Herfindahl-Hirschman concentration over category frequencies: sum(p_category^2).",
    "effective_number_of_categories": "effective_number_of_categories = exp(category_shannon_entropy).",
    "covered_sentence_share_formula": (
        "Answer sentence coverage groups answer sentences by provider/repeat and counts a sentence as covered when its "
        "best cited-source sparse TF-IDF similarity is at least 0.12. covered_sentence_share = covered sentences / answer sentences."
    ),
    "claim_support_formula": (
        "Claim support splits each answer into short claims, compares each claim to source evidence sentences with sparse TF-IDF cosine, "
        "then labels the best cited/searched support. strong_cited_support requires best cited score >= 0.30; supported_by_cited "
        "requires best cited score >= 0.18; searched_only_support means cited < 0.18 and searched >= 0.18; "
        "multi_source_weak_support requires at least two sources >= 0.14 and max support >= 0.12; otherwise weak_or_unsupported."
    ),
    "answer_record": (
        "One saved provider response for one prompt, provider, and logical repeat. It is loaded from the raw JSON path listed in the batch manifest."
    ),
    "answer_source_count": (
        "Cited and searched source counts are read from the raw answer JSON source_occurrences field when available, with batch-manifest counts as fallback."
    ),
    "answer_metadata_download": (
        "The metadata CSV contains one row per displayed answer. The JSONL download contains answer text and source rows for the same filtered set. "
        "Both downloads are enabled only after editor unlock."
    ),
}


SECTION_CAPTIONS: dict[str, str] = {
    "home_kpis": "These cards summarize package completeness, unresolved review workload, and total source evidence volume for the selected weekly period.",
    "artifact_kpis": "Artifact counts come from manifest.json and show what generated reports, charts, CSVs, and review inputs are available to the dashboard.",
    "status_chart": "Status counts show whether planned provider-prompt-repeat cells produced usable source-level data.",
    "package_timeline": "This timeline compares package-level unknown-domain workload and source evidence volume across refreshed weekly packages.",
    "report_downloads": "Reports are downloadable only in editor mode. The dashboard does not render report bodies inline so the visible UI remains English-only.",
    "batch_summary": "Batch rows come from outputs/batches and show how each package maps to physical collection manifests and logical repeats.",
    "batch_provider_status": "Provider status bars show where ok, partial, and failed cells are concentrated.",
    "source_category": "Categories group source actors such as government, mainstream news, academic, social media, and other.",
    "source_domain": "Domain counts exclude the other category in this view so high-signal known source actors are easier to compare.",
    "provider_preferences": "Provider preferences show which categories or domains each provider searched or cited most often within the selected package.",
    "unknown_queue": "The queue lists unresolved domains that need human classification before downstream category summaries are fully stable.",
    "multiweek_source": "This comparison uses selected weekly packages to show how source category and domain mix changes over time.",
    "enrichment": "Enrichment attributes are machine-visible source signals for triage and evidence quality review.",
    "review_queue": "High-priority rows are review workload, not legal-risk findings.",
    "manual_enrichment_evidence": "File 02 aggregate enrichment rows are shown with representative URL samples where the selected package contains matching source occurrences.",
    "faithful_relevance": "Relevance summarizes semantic alignment between answer text and searched or cited source text.",
    "faithful_diversity": "Diversity summarizes concentration and semantic repetition in searched or cited source pools.",
    "faithful_coverage": "Coverage summarizes how much answer text can be linked to available source evidence.",
    "claim_support": "Claim support is an automated proxy for evidence alignment, not a human fact-check.",
    "weekly_summary": "Package-level movement is useful for monitoring workload and stability, but it should be read with provider and source-role breakdowns.",
    "weekly_domain_churn": "Domain churn compares adjacent selected weekly packages and lists which domains entered or dropped out.",
    "weekly_diversity": "Diversity trends compare searched and cited source pools across selected weeks.",
    "manual_primary": "The combined unknown-domain file is the primary review workflow. Other review files are optional references and are downloadable only in editor mode.",
    "manual_upload": "Uploads are available only in editor mode, then validated and previewed before any explicit apply action.",
    "job_runner": "Dashboard jobs run server-side commands and write status plus terminal-style logs under outputs/dashboard_jobs.",
    "answer_filters": "Filters narrow the selected package to a topic, framing, provider, logical repeat, and validation status before answer inspection.",
    "answer_runs": "Each row is one provider answer for one prompt and repeat. Open a row to inspect answer text and source metadata.",
    "answer_detail": "The answer panel shows the saved model response exactly as stored in the raw provider JSON artifact.",
    "answer_sources": "Source cards show cited and searched source metadata from the raw JSON. Current packages do not include webpage snapshot images.",
    "answer_downloads": "Answer metadata downloads are available in editor mode only and are disabled in read-only viewer mode.",
}


ENRICHMENT_ATTRIBUTE_DEFINITIONS: dict[str, str] = {
    "fetch_status": "Whether enrichment fetched usable source text or had to fall back to weaker evidence such as snippet, title, URL, or missing text.",
    "analysis_text_basis": METRIC_DEFINITIONS["analysis_text_basis"],
    "license_status": METRIC_DEFINITIONS["license_status"],
    "paywall_status": METRIC_DEFINITIONS["paywall_status"],
    "robots_ai_status": METRIC_DEFINITIONS["robots_ai_status"],
    "tdm_reservation": METRIC_DEFINITIONS["tdm_reservation"],
    "partner_status": METRIC_DEFINITIONS["partner_status"],
    "attribution_status": METRIC_DEFINITIONS["attribution_status"],
    "overlap_status": METRIC_DEFINITIONS["overlap_status"],
    "review_risk_level": METRIC_DEFINITIONS["review_risk_level"],
}


COLUMN_DEFINITIONS: dict[str, str] = {
    "package": "Package directory or source label for a generated weekly artifact package.",
    "week": "The seven-day weekly period displayed in the dashboard.",
    "week_start": "Start date of the displayed weekly period.",
    "week_end": "End date of the displayed weekly period.",
    "collection": "Physical collection date or batch label used to build the weekly package.",
    "display_label": "Human-readable package label combining weekly period and collection source.",
    "generated_at": "Timestamp from manifest.json showing when the package was generated.",
    "planned_cells": METRIC_DEFINITIONS["planned_cells"],
    "ok": METRIC_DEFINITIONS["ok"],
    "partial": METRIC_DEFINITIONS["partial"],
    "failed": METRIC_DEFINITIONS["failed"],
    "unknown_domains": METRIC_DEFINITIONS["unknown_domains"],
    "source_occurrences": METRIC_DEFINITIONS["source_occurrences"],
    "reports": "Number of generated Markdown reports listed in manifest.json.",
    "charts": "Number of generated chart image artifacts listed in manifest.json.",
    "data_files": "Number of generated CSV/data artifacts listed in manifest.json.",
    "review_inputs": "Number of review input files listed in manifest.json.",
    "occurrences": "Number of source occurrences represented by an aggregate review row.",
    "evidence_status": "Whether the dashboard found representative URL samples for an aggregate review row.",
    "suggested_georgia_review_status": "Suggested annotation status for the reviewer; needs_url_sample means do not infer evidence from the aggregate row alone.",
    "match_level": "How the evidence sample was matched: provider+domain+category is strongest, domain-only is weakest.",
    "sample_count": "Number of representative URL samples attached to the aggregate row.",
    "sample_urls": "Representative source URLs found for the aggregate review row.",
    "sample_titles": "Titles for the representative source URLs, when available.",
    "sample_source_roles": "Whether the sample URLs appeared as cited or searched sources.",
    "sample_prompts": "Prompt IDs where the sample URLs appeared.",
    "sample_repeats": "Logical repeat indices where the sample URLs appeared.",
    "sample_evidence_excerpt": "Provider snippet or captured source excerpt for the sample URL; it is a starting point, not the full legal evidence.",
    "batch_name": "Physical collection or enrichment batch manifest name.",
    "logical_repeats": "The logical repeat indices represented by this batch.",
    "repeat_start": "First logical repeat represented by this batch.",
    "jobs": "Number of provider-prompt jobs in the batch manifest.",
    "provider": "LLM/search provider: Anthropic, Gemini, OpenAI, or Perplexity.",
    "status": "Validation status for a provider-prompt-repeat cell.",
    "progress": "Dashboard job progress in the range 0 to 1, based on job lifecycle state rather than provider-level substeps.",
    "returncode": "Process return code for a completed dashboard job. Zero means the command exited successfully.",
    "prompt_id": "Prompt identifier from prompts.yaml.",
    "attempt_no": "Physical attempt number. It is provenance, not the analytic repeat index.",
    "error": "Provider/runtime/validation error text if available.",
    "source_role": METRIC_DEFINITIONS["source_role"],
    "rank": "Provider/source-order rank for the source within the cited or searched source pool.",
    "title": "Source title captured by the provider or enrichment step.",
    "category": METRIC_DEFINITIONS["category"],
    "publisher": "Human-readable source actor or publisher name when available.",
    "country": "Country metadata from domains.yaml or review import, when available.",
    "outlet_type": "Source/outlet type metadata from domains.yaml or review import, when available.",
    "domain": "Normalized bare source domain.",
    "count": "Count of source occurrences in the selected grouping.",
    "share": METRIC_DEFINITIONS["share"],
    "share_excluding_other_category": "Domain share after rows categorized as other are excluded.",
    "type": "Preference table level, usually category or domain_excluding_other_category.",
    "value": "The category or domain value being counted in a provider preference table.",
    "total_occurrences": "Total unresolved-domain occurrences across searched and cited roles.",
    "searched_occurrences": "Occurrences where this domain appeared in searched/retrieved sources.",
    "cited_occurrences": "Occurrences where this domain appeared in cited sources.",
    "unique_urls": "Unique normalized URLs observed for this domain or source pool.",
    "unique_prompts": "Number of prompts in which the domain appeared.",
    "first_repeat": "First logical repeat in which the domain appeared.",
    "last_repeat": "Last logical repeat in which the domain appeared.",
    "top_provider": "Provider with the most occurrences for the domain.",
    "top_pool": "Whether the domain appears most often in searched or cited sources.",
    "suggested_category": "Current automatic or registry-derived suggested source category.",
    "collaborator_category": "Human-reviewed category to import into domains.yaml.",
    "collaborator_publisher": "Human-reviewed publisher/source-actor name to import into domains.yaml.",
    "collaborator_notes": "Reviewer notes preserved as registry review_note metadata.",
    "remove": "Review flag meaning the row should be ignored for import.",
    "attribute": "Enrichment attribute being summarized.",
    "source_role_attribute": "Whether the enrichment row summarizes searched or cited source occurrences.",
    "analysis_text_basis": METRIC_DEFINITIONS["analysis_text_basis"],
    "review_risk_level": METRIC_DEFINITIONS["review_risk_level"],
    "license_status": METRIC_DEFINITIONS["license_status"],
    "paywall_status": METRIC_DEFINITIONS["paywall_status"],
    "robots_ai_status": METRIC_DEFINITIONS["robots_ai_status"],
    "tdm_reservation": METRIC_DEFINITIONS["tdm_reservation"],
    "partner_status": METRIC_DEFINITIONS["partner_status"],
    "attribution_status": METRIC_DEFINITIONS["attribution_status"],
    "overlap_status": METRIC_DEFINITIONS["overlap_status"],
    "repeat_index": "Analytic repeat index, normally 1 to 4 in these packages.",
    "runs": "Number of provider/prompt/repeat runs represented by a summary row.",
    "mean_source_count": "Average number of sources in the summarized source pools.",
    "mean_unique_domains": "Average unique domain count in the summarized source pools.",
    "mean_effective_domains": METRIC_DEFINITIONS["mean_effective_domains"],
    "mean_domain_hhi": "Average domain concentration HHI across summarized source pools.",
    "mean_pairwise_dense_similarity": "Average dense embedding cosine similarity between source-source pairs.",
    "mean_pairwise_sparse_similarity": "Average sparse TF-IDF cosine similarity between source-source pairs.",
    "mean_redundancy_score": METRIC_DEFINITIONS["mean_redundancy_score"],
    "mean_semantic_diversity_score": METRIC_DEFINITIONS["mean_semantic_diversity_score"],
    "source_count": "Number of source occurrences in one source pool.",
    "unique_domains": "Raw unique domain count in one source pool.",
    "unique_categories": "Raw unique category count in one source pool.",
    "domain_shannon_entropy": METRIC_DEFINITIONS["domain_shannon_entropy"],
    "domain_hhi": METRIC_DEFINITIONS["domain_hhi"],
    "effective_number_of_domains": METRIC_DEFINITIONS["effective_number_of_domains"],
    "category_shannon_entropy": METRIC_DEFINITIONS["category_shannon_entropy"],
    "category_hhi": METRIC_DEFINITIONS["category_hhi"],
    "effective_number_of_categories": METRIC_DEFINITIONS["effective_number_of_categories"],
    "redundancy_score": METRIC_DEFINITIONS["redundancy_score"],
    "semantic_diversity_score": METRIC_DEFINITIONS["semantic_diversity_score"],
    "mean_relevance": METRIC_DEFINITIONS["mean_relevance"],
    "median_relevance": "Median answer-source relevance score for the summarized slice.",
    "mean_importance": METRIC_DEFINITIONS["mean_importance"],
    "median_importance": "Median source-importance score for the summarized slice.",
    "mean_dense_similarity": "Average dense answer/source cosine similarity.",
    "mean_sparse_similarity": "Average sparse TF-IDF answer/source cosine similarity.",
    "strong_or_moderate_support_share": METRIC_DEFINITIONS["strong_or_moderate_support_share"],
    "content_available_share": "Share of source occurrences with usable fetched/snippet/title text for analysis.",
    "answer_sentences": "Number of answer sentences considered for coverage.",
    "covered_sentence_share": METRIC_DEFINITIONS["covered_sentence_share"],
    "mean_sentence_source_similarity": "Average sparse similarity between answer sentences and their best cited source sentence.",
    "median_sentence_source_similarity": "Median answer-sentence to cited-source sparse similarity.",
    "claim_index": "Ordinal claim number extracted from an answer.",
    "claim_text": "Short claim span extracted from the answer text.",
    "best_cited_support_score": "Highest sparse TF-IDF support score from cited source evidence sentences.",
    "best_searched_support_score": "Highest sparse TF-IDF support score from searched source evidence sentences.",
    "best_any_support_score": "Highest sparse TF-IDF support score from any searched or cited evidence sentence.",
    "claim_support_label": METRIC_DEFINITIONS["claim_support_label"],
    "claim_supported_by_cited": "Boolean flag: best cited support score is at least 0.18.",
    "claim_supported_by_searched": "Boolean flag: best searched support score is at least 0.18.",
    "searched_only_support": "Boolean flag: searched evidence crosses 0.18 but cited evidence does not.",
    "weak_or_unsupported": "Boolean flag for claims without clear automated searched/cited support.",
    "multi_source_support_count": "Number of distinct sources with support score at least 0.14.",
    "cited_support_count": "Number of cited evidence sentences with support score at least 0.12.",
    "searched_support_count": "Number of searched evidence sentences with support score at least 0.12.",
    "contradiction_signal_proxy": "Simple negation-mismatch flag when best support is strong; proxy only.",
    "transition": "Adjacent weekly comparison pair.",
    "previous_week": "Earlier weekly period in a churn comparison.",
    "current_week": "Later weekly period in a churn comparison.",
    "previous_domains": "Number of known-category domains in the earlier package.",
    "current_domains": "Number of known-category domains in the later package.",
    "new_domains": METRIC_DEFINITIONS["new_domains"],
    "dropped_domains": METRIC_DEFINITIONS["dropped_domains"],
    "sample_new_domains": "Small sample of domains that entered in the later package.",
    "sample_dropped_domains": "Small sample of domains that dropped out in the later package.",
    "answer": "The provider-generated answer text saved in the raw JSON file.",
    "answer_preview": "The first part of the answer text, used only to identify the run in a compact table.",
    "answer_chars": "Number of characters in the saved answer text.",
    "model": "Provider model identifier recorded in the raw JSON artifact.",
    "timestamp": "Timestamp recorded for the saved provider answer.",
    "retrieval_mode": "Collection mode used for the run, usually web_search in these weekly packages.",
    "n_cited": "Number of source occurrences explicitly cited in the answer.",
    "n_searched": "Number of source occurrences returned in the searched or retrieved pool.",
    "website": "Display website/domain for a source URL.",
    "url": "Source URL captured by the provider or resolver.",
    "normalized_url": "Canonicalized URL used for deduplication where available.",
    "snippet": "Provider snippet or captured source text excerpt where available.",
    "published_date": "Publication date metadata if the provider or enrichment step captured one.",
    "citation_marker": "Citation marker linking a source to answer text when the provider returned it.",
    "cited_text": "Answer span or citation-adjacent text associated with the source, where available.",
    "snapshot_path": "Optional path to a captured webpage snapshot image. Current packages normally leave this empty.",
    "snapshot_available": "True only when a captured source snapshot path is present.",
}


PAGE_COLUMN_GROUPS: dict[str, tuple[str, ...]] = {
    "home": ("week", "collection", "generated_at", "planned_cells", "ok", "partial", "failed", "unknown_domains", "source_occurrences", "reports", "charts", "data_files", "review_inputs"),
    "weekly_run_setup": ("week", "collection", "batch_name", "logical_repeats", "status", "progress", "returncode"),
    "batch_progress": ("batch_name", "logical_repeats", "repeat_start", "jobs", "ok", "partial", "failed", "provider", "prompt_id", "attempt_no", "error"),
    "source_category": ("source_role", "provider", "category", "domain", "count", "share", "share_excluding_other_category", "type", "value", "unknown_domains", "total_occurrences", "top_provider", "top_pool"),
    "enrichment": ("source_role", "attribute", "provider", "value", "count", "share", "analysis_text_basis", "license_status", "paywall_status", "robots_ai_status", "tdm_reservation", "partner_status", "attribution_status", "overlap_status", "review_risk_level"),
    "faithful_diversity": ("repeat_index", "provider", "source_role", "runs", "mean_relevance", "mean_importance", "strong_or_moderate_support_share", "covered_sentence_share", "mean_semantic_diversity_score", "mean_redundancy_score", "mean_effective_domains", "claim_support_label", "best_cited_support_score", "best_searched_support_score"),
    "weekly_comparison": ("week", "provider", "source_role", "category", "domain", "count", "share", "transition", "new_domains", "dropped_domains", "mean_semantic_diversity_score", "mean_redundancy_score", "mean_effective_domains"),
    "manual_review": ("domain", "total_occurrences", "searched_occurrences", "cited_occurrences", "unique_urls", "unique_prompts", "suggested_category", "collaborator_category", "collaborator_publisher", "collaborator_notes", "remove", "review_risk_level", "occurrences", "evidence_status", "suggested_georgia_review_status", "match_level", "sample_count", "sample_urls", "sample_evidence_excerpt"),
    "answer_explorer": ("week", "collection", "batch_name", "provider", "topic", "framing", "prompt_id", "prompt_text", "repeat_index", "attempt_no", "status", "model", "timestamp", "retrieval_mode", "n_cited", "n_searched", "answer_preview", "answer_chars", "source_role", "rank", "title", "website", "url", "snippet", "citation_marker", "cited_text", "snapshot_path", "snapshot_available"),
}


FORMULA_GROUPS: dict[str, tuple[str, ...]] = {
    "home": ("planned_cells", "source_occurrences", "unknown_domains"),
    "source_category": ("share", "domain_shannon_entropy", "domain_hhi", "effective_number_of_domains"),
    "enrichment": (
        "fetch_status",
        "analysis_text_basis",
        "license_status",
        "paywall_status",
        "robots_ai_status",
        "tdm_reservation",
        "partner_status",
        "attribution_status",
        "overlap_status",
        "review_risk_level",
    ),
    "faithful_diversity": (
        "answer_source_relevance_score",
        "source_importance_score",
        "redundancy_score",
        "semantic_diversity_score",
        "domain_shannon_entropy",
        "domain_hhi",
        "effective_number_of_domains",
        "covered_sentence_share_formula",
        "claim_support_formula",
    ),
    "weekly_comparison": (
        "new_domains",
        "dropped_domains",
        "semantic_diversity_score",
        "redundancy_score",
        "effective_number_of_domains",
    ),
    "answer_explorer": ("answer_record", "answer_source_count", "answer_metadata_download"),
}


def metric_definition(name: str) -> str:
    return METRIC_DEFINITIONS.get(name, "Metric definition is not available for this field.")


def section_caption(name: str) -> str:
    return SECTION_CAPTIONS.get(name, name)


def page_description(name: str) -> str:
    return PAGE_DESCRIPTIONS.get(name, "")


def column_definitions_for_page(name: str) -> list[tuple[str, str]]:
    return [(column, COLUMN_DEFINITIONS.get(column, "")) for column in PAGE_COLUMN_GROUPS.get(name, ())]


def formulas_for_page(name: str) -> list[tuple[str, str]]:
    return [(metric, METRIC_DEFINITIONS.get(metric, "")) for metric in FORMULA_GROUPS.get(name, ())]


def column_definition(name: str) -> str:
    return COLUMN_DEFINITIONS.get(name, METRIC_DEFINITIONS.get(name, "Definition is not available for this field."))
