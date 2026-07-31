"""硅基纸片人圆桌讨论系统 — 共享 Pydantic 数据模型"""

from typing import List

from pydantic import BaseModel, Field


class UpdatedEmotion(BaseModel):
    valence: float = Field(ge=-1.0, le=1.0)
    arousal: float = Field(ge=0.0, le=1.0)
    dominance: float = Field(ge=0.0, le=1.0)
    label: str


class DialogueOutput(BaseModel):
    inner_thought: str
    spoken_response: str
    action_tag: str
    updated_emotion: UpdatedEmotion

    def public_text(self) -> str:
        """其他角色看到的发言"""
        return f"{self.action_tag}\n{self.spoken_response}"


class ModeratorOutput(BaseModel):
    max_consensus: str
    core_clashes: List[str]
    emergent_insights: List[str]
    golden_quotes: List[str]
    actionable_items: List[str]
    # Q4/R2: visionary 收敛用——本场涌现的新分析框架
    novel_frameworks: List[str] = Field(default_factory=list)
