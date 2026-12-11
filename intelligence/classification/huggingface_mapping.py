"""Deterministic mapping from Hugging Face ``pipeline_tag`` to the taxonomy.

Unknown or missing tags map to nothing rather than a guess.
See https://huggingface.co/docs/hub/models-widgets#widget-types for tags.
"""

from __future__ import annotations

_NLP = "natural-language-processing"
_CV = "computer-vision"
_AUDIO = "speech-and-audio"

HF_PIPELINE_TO_TAXONOMY: dict[str, tuple[str, ...]] = {
    "text-generation": (_NLP,),
    "text2text-generation": (_NLP,),
    "text-classification": (_NLP,),
    "token-classification": (_NLP,),
    "zero-shot-classification": (_NLP,),
    "question-answering": (_NLP,),
    "table-question-answering": (_NLP,),
    "summarization": (_NLP,),
    "translation": (_NLP,),
    "fill-mask": (_NLP,),
    "sentence-similarity": (_NLP, "information-retrieval"),
    "feature-extraction": ("information-retrieval",),
    "text-ranking": ("information-retrieval",),
    "image-classification": (_CV,),
    "image-segmentation": (_CV,),
    "object-detection": (_CV,),
    "depth-estimation": (_CV,),
    "mask-generation": (_CV,),
    "image-feature-extraction": (_CV,),
    "zero-shot-image-classification": (_CV,),
    "zero-shot-object-detection": (_CV,),
    "text-to-image": (_CV,),
    "image-to-image": (_CV,),
    "unconditional-image-generation": (_CV,),
    "image-to-video": (_CV,),
    "text-to-video": (_CV,),
    "video-classification": (_CV,),
    "image-to-text": (_CV, _NLP),
    "image-text-to-text": (_CV, _NLP),
    "visual-question-answering": (_CV, _NLP),
    "video-text-to-text": (_CV, _NLP),
    "automatic-speech-recognition": (_AUDIO,),
    "text-to-speech": (_AUDIO,),
    "text-to-audio": (_AUDIO,),
    "audio-classification": (_AUDIO,),
    "audio-to-audio": (_AUDIO,),
    "audio-text-to-text": (_AUDIO, _NLP),
    "robotics": ("robotics",),
    "reinforcement-learning": ("machine-learning",),
    "tabular-classification": ("data-science",),
    "tabular-regression": ("data-science",),
    "time-series-forecasting": ("data-science",),
}


def map_pipeline_tag(pipeline_tag: str | None) -> tuple[str, ...]:
    if not pipeline_tag:
        return ()
    return HF_PIPELINE_TO_TAXONOMY.get(pipeline_tag.strip(), ())
