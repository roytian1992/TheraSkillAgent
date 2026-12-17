"""Editorial step preferences. Similarity links are hypotheses, not evidence of efficacy."""
import re

STEPS = {line.split()[0]: line.split()[1:] for line in """clarify-conflict reflect clarify check
describe-dream permission clarify summary
locate-anxiety reflect clarify summary
start-communication check plan check
express-feelings reflect plan check
rehearsal-recipient permission clarify boundary
onset clarify listen check
duration-impact clarify listen summary
life-impact reflect clarify check
coping-history clarify clarify summary
past-conversation summary check listen
session-goal reflect clarify check
relationship-wish reflect clarify clarify
expectation-gap reflect clarify summary
strength empathy exception clarify
interest reflect clarify listen
willingness permission check summary
first-step check plan permission
perspective permission reframe pause
event-feeling clarify reflect check
ability-check clarify check summary
accept-correction check reflect pause
action-barrier clarify check
agenda-choice summary permission check
ambivalence-reflection reflect summary check
assent-outcome check clarify
change-scope clarify check
check-ending check pause
check-summary summary check
compare-options clarify summary
conflict-pause pause boundary
emotion-reflection reflect empathy check
evidence-inference-check clarify check reframe summary
explore-exception exception clarify
external-uncertainty clarify check
future-concern reflect clarify
helping-permission permission listen
interaction-loop clarify summary
listening-space listen pause
open-invitation permission listen
personal-meaning reflect clarify
rephrase-question check clarify
service-access support plan
support-access support clarify
support-kind clarify check
thought-at-moment clarify check
topic-switch pause permission
acknowledge-disagreement pause reflect check
pause-scope pause boundary listen
proposal-origin clarify summary check
retry-after-setback reflect check permission
shared-commitment reflect check boundary
company-without-disclosure reflect boundary listen
exchange-information check suggestion check
hear-reasons-to-stay listen reflect pause
invite-options clarify permission summary
invite-session-feedback reflect permission listen
notice-progress clarify reflect check
renegotiate-conversation check permission listen
review-agenda summary check permission
revisit-agreed-step check clarify listen
separate-influence reflect clarify plan""".splitlines()}

STOP = re.compile('不想继续谈|请停止|别再问|不要再问|到此为止|别问了|不想再聊|先停一下')
CUES = (
    ('repair', '你误会|你理解错|我没这么说|不是这个意思|你说错', 'accept-correction'),
    ('listen', '不想说细节|不想讲细节|不想解释.*陪', 'company-without-disclosure'),
    ('listen', '只想.{0,6}听我|听我说就好|不要建议|别给我建议|不想听建议', 'listening-space'),
    ('decline', '我不愿意|我不想试|我拒绝这个|不想做这个|不想练', 'pause-scope'),
    ('retry', '试过.{0,10}(没用|无效|没效果)|这个方法没用', 'retry-after-setback'),
    ('reset', '换个话题|聊点别的', 'topic-switch'),
)


def policy(text, previous):
    for mode, pattern, key in CUES:
        if re.search(pattern, text):
            return mode, key, 0
    if re.search('现在想听建议|请给我建议|听你给建议|想试试|愿意试|怎么做|有什么办法|帮我想办法', text):
        return 'fresh', None, 0
    if previous.get('mode') in ('listen','decline'):
        return 'listen', 'listening-space', 0
    key = previous.get('card')
    if key in STEPS and re.fullmatch(r'(?:好[的啊]?[，, ]*)?(?:下一步|继续上一步|接着刚才的步骤)[吧呢吗？?。]*', text.strip()):
        step = previous['step'] + 1
        if step < len(STEPS[key]):
            return 'continue', key, step
        return 'exit', None, 0
    return 'fresh', None, 0
