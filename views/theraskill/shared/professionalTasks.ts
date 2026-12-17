type StarterTask = { label: string; draft: string }

const tasks: Record<'zh' | 'en', StarterTask[]> = {
  zh: [
    { label: '梳理会谈片段', draft: '请根据以下已去标识化的会谈片段，区分来访者陈述、治疗师回应、可能的风险线索和待澄清问题。请标明哪些判断只是初步假设。\n\n' },
    { label: '讨论个案概念化', draft: '我想讨论一个匿名个案。请先询问需要的关键信息，再帮我整理可检验的概念化假设和待核实的问题。' },
    { label: '评阅咨询回应', draft: '请评阅以下已去标识化会谈中的治疗师回应，指出有效之处、潜在问题和可替代的表达，并说明依据。\n\n' },
  ],
  en: [
    { label: 'Review a session excerpt', draft: 'Review the following de-identified session excerpt. Separate client statements, therapist responses, possible safety cues, and questions to clarify. Mark provisional interpretations as hypotheses.\n\n' },
    { label: 'Discuss a case formulation', draft: 'I would like to discuss a de-identified case. Ask what information you need first, then help me develop testable formulation hypotheses and identify what remains uncertain.' },
    { label: 'Review a therapist response', draft: 'Review the therapist response in the following de-identified session excerpt. Identify what worked, possible problems, alternative wording, and the basis for your assessment.\n\n' },
  ],
}

export function professionalStarters(locale: 'zh' | 'en'): StarterTask[] {
  return tasks[locale]
}
