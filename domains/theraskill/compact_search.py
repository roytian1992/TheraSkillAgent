"""Bound method lookups to explicitly named annotation systems when unambiguous."""
import re
from .compact_hybrid import HybridLibrary


def method_scope(query):
    topics=set()
    if re.search(r"动机式访谈|动机性访谈|motivational interviewing|annomi|\bmi\b",query,re.I):
        if re.search(r"转录质量|会谈质量|整体质量|quality",query,re.I):
            topics.add("mi_quality_rubric")
        elif not re.search(r"改变言语|改变语言|维持言语|change talk|sustain talk",query,re.I):
            topics.add("mi_method_step")
    if re.search(r"共情标注|共情维度|empathy",query,re.I):
        topics.add("empathy_quality_rubric")
    if re.search(r"改变言语|改变语言|维持言语|change talk|sustain talk",query,re.I):
        topics.add("change_talk_pattern")
    if re.search(r"思维陷阱|认知歪曲|认知扭曲|全或无|非黑即白|thinking traps?",query,re.I):
        topics.add("thinking_trap_unit")
    return next(iter(topics)) if len(topics)==1 else None


class ScopedLibrary(HybridLibrary):
    def fuse(self,text,matrix,*,lane,topic=None,limit=3,exclude_sources=()):
        if lane=="method" and topic is None:
            topic=method_scope(text)
        return super().fuse(text,matrix,lane=lane,topic=topic,limit=limit,exclude_sources=exclude_sources)
