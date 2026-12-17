from dataclasses import dataclass


@dataclass(frozen=True)
class Question:
    id: int
    text: str
    fields: tuple[str, ...]


QUESTIONS = (
    Question(1, "May I know your name?", ("name", "surname",)),
    Question(2, "May I ask how old you are?", ("age",)),
    Question(3, "If you're comfortable sharing, are you a man, woman, or non-binary?", ("gender",)),
    Question(4, "Who would you be interested in dating: men, women, non-binary, or everyone?", ("interestedIn",)),
    Question(5, "May I know which city you live in?", ("location",)),
    Question(6, "Could you share your height with me?", ("heightCm",)),
    Question(7, "Could you tell me a little about what you do for work?", ("profession",)),
    Question(8, "What is your education level (High School, Tech School, In College, Bachelors, In Grad School, Masters, or PhD), and which university?", ("education", "university",)),
    Question(9, "Could you tell me what you enjoy doing in your free time?", ("hobbies",)),
    Question(10, "How would you describe your personality in your own words?", ("personalityType",)),
    Question(11, "What kind of relationship are you looking for: long-term relationship, short-term relationship, fun partner, Netflix and chill, new friends, or still figuring out?", ("lookingFor",)),
    Question(12, "May I ask what age range you'd prefer in a partner?", ("preferredAgeMin", "preferredAgeMax",)),
    Question(13, "If you're comfortable sharing, have you been in a relationship before?", ("relationshipHistory",)),
    Question(14, "What qualities would you most appreciate in a partner?", ("partnerQualities",)),
    Question(15, "Could you tell me what matters most to you in a relationship?", ("relationshipValues",)),
    Question(16, "May I ask if you drink alcohol: yes, no, or occasionally?", ("drinking",)),
    Question(17, "May I ask if you smoke: yes, no, or occasionally?", ("smoking",)),
    Question(18, "How often do you exercise: everyday, often, sometimes, or never?", ("workout",)),
    Question(19, "Are there any lifestyle habits you'd appreciate in a partner?", ("partnerLifestylePreferences",)),
    Question(20, "If you're comfortable sharing, what role does religion or spirituality play in your life?", ("religiousBeliefs",)),
    Question(21, "Would you be open to dating someone whose religious beliefs differ from yours: yes, no, or open?", ("interfaithPreference",)),
    Question(22, "Are there any boundaries or deal-breakers you'd like to share?", ("dealBreakers",)),
    Question(23, "Is there anything else you'd like your future partner to know about you?", ("introduction",)),
)
BY_ID = {q.id: q for q in QUESTIONS}
