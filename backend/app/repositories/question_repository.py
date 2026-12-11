from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.question import Question


class QuestionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_by_quiz(self, quiz_id: int) -> list[Question]:
        stmt = select(Question).where(Question.quiz_id == quiz_id).order_by(Question.id)
        return list(self.db.scalars(stmt).all())

    def get(self, question_id: int) -> Question | None:
        return self.db.get(Question, question_id)

    def create(
        self,
        *,
        quiz_id: int,
        prompt: str,
        options: list[str],
        correct_index: int,
        source: str = "manual",
    ) -> Question:
        question = Question(
            quiz_id=quiz_id,
            prompt=prompt,
            options=options,
            correct_index=correct_index,
            source=source,
        )
        self.db.add(question)
        self.db.commit()
        self.db.refresh(question)
        return question

    def save(self, question: Question) -> Question:
        self.db.add(question)
        self.db.commit()
        self.db.refresh(question)
        return question

    def delete(self, question: Question) -> None:
        self.db.delete(question)
        self.db.commit()
