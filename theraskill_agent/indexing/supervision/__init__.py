"""Bilingual supervision knowledge for a local development workspace."""
PROFILE = "supervision-bilingual-v1"
UNIT_FORMAT = "theraskill.supervision-unit.v1"
CARD_FILE = "configs/theraskill/supervision_core_cards.json"
ROUTE = "supervision_training"
FAMILY = "therapy_process"
ROLE = "supervision_principle"
AREAS = {
    "action": "行动与练习", "agency": "自主与选择", "assessment": "经历与影响",
    "boundaries": "选择与界限", "communication": "沟通", "coping": "应对",
    "emotion": "情绪", "expectations": "期待与标准", "experience": "主观体验",
    "family": "家庭", "identity": "自我理解", "interpretation": "解释与核对",
    "loss": "丧失", "relationships": "关系", "services": "服务与资源",
    "session": "会谈过程", "study": "学业", "support": "支持", "work": "工作",
    "safeguarding": "保护复核",
}
RESTRICTED = frozenset({"O3", "Q17"})
ALLOWED = "供心理咨询训练和督导核对会谈过程，仅作候选参考"
FORBIDDEN = "不得据此推断来访者背景、作诊断或风险判断，不得将场景当作证据或照搬回复"


def is_profile(manifest):
    source = (manifest or {}).get("input") or {}
    if source.get("profile") == PROFILE:
        return True
    if "supervision" in (manifest or {}) or str(source.get("profile", "")).startswith("supervision-"):
        raise ValueError("Unsupported supervision index profile. Use its matching application.")
    return False
