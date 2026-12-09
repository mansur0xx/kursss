"use client";

import { useCallback, useEffect, useState } from "react";
import {
  apiCreateQuiz,
  apiGenerateQuestions,
  apiGetMe,
  apiGetQuiz,
  apiListQuizzes,
  apiPublishQuiz,
  apiSubmitAttempt,
  apiUpdateQuestion,
  type AttemptRead,
  type QuestionRead,
  type QuizDetailRead,
  type QuizRead,
  type UserRead,
} from "@/lib/api";
import { initAuth, login, logout } from "@/lib/auth";

export default function HomePage() {
  const [authReady, setAuthReady] = useState(false);
  const [user, setUser] = useState<UserRead | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Quizzes state
  const [quizzes, setQuizzes] = useState<QuizRead[]>([]);
  const [selectedQuiz, setSelectedQuiz] = useState<QuizDetailRead | null>(null);

  // Teacher: create quiz
  const [newTitle, setNewTitle] = useState("");
  const [newTopic, setNewTopic] = useState("");

  // Teacher: AI generate state
  const [aiTopic, setAiTopic] = useState("");
  const [aiCount, setAiCount] = useState(3);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiSource, setAiSource] = useState<string | null>(null);
  const [aiWarning, setAiWarning] = useState<string | null>(null);
  const [draftQuestions, setDraftQuestions] = useState<QuestionRead[]>([]);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  // Student: attempt state
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [attemptResult, setAttemptResult] = useState<AttemptRead | null>(null);

  const loadQuizzes = useCallback(async () => {
    const list = await apiListQuizzes();
    setQuizzes(list);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const authenticated = await initAuth();
        if (!active) return;
        if (authenticated) {
          const me = await apiGetMe();
          if (!active) return;
          setUser(me);
          await loadQuizzes();
        }
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Жүйеге қосылу қатесі");
      } finally {
        if (active) setAuthReady(true);
      }
    })();
    return () => {
      active = false;
    };
  }, [loadQuizzes]);

  async function handleLogin() {
    setError(null);
    try {
      await login();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Keycloak-қа өту қатесі");
    }
  }

  async function handleLogout() {
    setError(null);
    try {
      await logout();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Шығу қатесі");
    }
  }

  async function handleSelectQuiz(quizId: number) {
    setError(null);
    setSavedNotice(null);
    setAttemptResult(null);
    setAnswers({});
    try {
      const detail = await apiGetQuiz(quizId);
      setSelectedQuiz(detail);
      setDraftQuestions(detail.questions);
      if (!aiTopic && detail.topic) {
        setAiTopic(detail.topic);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Тестті жүктеу қатесі");
    }
  }

  async function handleCreateQuiz(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiCreateQuiz({ title: newTitle.trim(), topic: newTopic.trim() });
      setNewTitle("");
      setNewTopic("");
      await loadQuizzes();
      await handleSelectQuiz(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Тест құру қатесі");
    }
  }

  async function handleGenerateAI(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedQuiz) return;
    setError(null);
    setSavedNotice(null);
    setAiLoading(true);
    try {
      const res = await apiGenerateQuestions(selectedQuiz.id, {
        topic: aiTopic.trim(),
        count: aiCount,
      });
      setAiSource(res.source);
      setAiWarning(res.warning);
      const updated = await apiGetQuiz(selectedQuiz.id);
      setSelectedQuiz(updated);
      setDraftQuestions(updated.questions);
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI сұрақ генерациясы қатесі");
    } finally {
      setAiLoading(false);
    }
  }

  function updateDraftField(
    qId: number,
    updater: (q: QuestionRead) => QuestionRead
  ) {
    setDraftQuestions((prev) => prev.map((q) => (q.id === qId ? updater(q) : q)));
  }

  async function handleVerifyAndSave(q: QuestionRead) {
    setError(null);
    setSavedNotice(null);
    try {
      const saved = await apiUpdateQuestion(q.id, {
        prompt: q.prompt,
        options: q.options,
        correct_index: q.correct_index ?? 0,
      });
      setDraftQuestions((prev) => prev.map((item) => (item.id === saved.id ? saved : item)));
      setSavedNotice(`Сұрақ #${saved.id} тексеріліп сақталды.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Сұрақты сақтау қатесі");
    }
  }

  async function handlePublishQuiz() {
    if (!selectedQuiz) return;
    setError(null);
    setSavedNotice(null);
    try {
      await apiPublishQuiz(selectedQuiz.id);
      await loadQuizzes();
      await handleSelectQuiz(selectedQuiz.id);
      setSavedNotice("Тест жарияланды — енді студенттерге қолжетімді.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Жариялау қатесі");
    }
  }

  async function handleSubmitAttempt(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedQuiz) return;
    setError(null);
    try {
      const ordered = selectedQuiz.questions.map((q) => answers[q.id] ?? 0);
      const result = await apiSubmitAttempt(selectedQuiz.id, ordered);
      setAttemptResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Жауапты жіберу қатесі");
    }
  }

  if (!authReady) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16 text-center text-slate-600 dark:text-slate-300">
        Жүктелуде...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="max-w-xl mx-auto px-4 py-16">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-8 text-center shadow-sm">
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white mb-2">
            QuizAI — Тестілеу платформасы
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mb-6">
            Жүйеге кіру тек Keycloak OIDC (PKCE S256) арқылы жүзеге асады.
          </p>

          {error && (
            <div className="mb-4 p-3 rounded-lg bg-red-50 dark:bg-red-950/50 border border-red-200 dark:border-red-800 text-red-700 dark:text-red-300 text-sm text-left">
              {error}
            </div>
          )}

          <button
            type="button"
            onClick={handleLogin}
            className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-semibold py-3 px-6 rounded-xl transition"
          >
            Keycloak арқылы кіру
          </button>
        </div>
      </div>
    );
  }

  const isTeacherOrAdmin = user.role === "teacher" || user.role === "admin";

  return (
    <div className="max-w-5xl mx-auto px-4 py-8 space-y-6">
      {/* Пайдаланушы панелі */}
      <div className="flex flex-wrap items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4">
        <div>
          <div className="font-semibold text-slate-900 dark:text-white">
            {user.full_name}{" "}
            <span className="ml-2 inline-block px-2 py-0.5 text-xs rounded-full bg-indigo-100 dark:bg-indigo-900 text-indigo-700 dark:text-indigo-200">
              {user.role}
            </span>
          </div>
          <div className="text-xs text-slate-500">{user.email}</div>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="px-4 py-2 text-sm font-medium rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          Шығу
        </button>
      </div>

      {/* Кез келген API қатесі экранда — бет құламайды */}
      {error && (
        <div
          role="alert"
          className="p-4 rounded-xl bg-red-50 dark:bg-red-950/50 border border-red-200 dark:border-red-800 text-red-700 dark:text-red-300 text-sm"
        >
          <strong>Қате:</strong> {error}
        </div>
      )}

      {savedNotice && (
        <div className="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 text-sm">
          {savedNotice}
        </div>
      )}

      {/* Рөлге қарай экран: Мұғалім / Әкімші */}
      {isTeacherOrAdmin ? (
        <div className="grid md:grid-cols-3 gap-6">
          {/* Сол баған: Тест құру және тізім */}
          <div className="space-y-4">
            <form
              onSubmit={handleCreateQuiz}
              className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 space-y-3"
            >
              <h2 className="font-semibold text-slate-900 dark:text-white">Жаңа тест құру</h2>
              <input
                type="text"
                required
                minLength={1}
                maxLength={200}
                placeholder="Тест атауы"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
              />
              <input
                type="text"
                maxLength={120}
                placeholder="Тақырыбы"
                value={newTopic}
                onChange={(e) => setNewTopic(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
              />
              <button
                type="submit"
                className="w-full bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold py-2 rounded-lg"
              >
                Құру
              </button>
            </form>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 space-y-2">
              <h2 className="font-semibold text-slate-900 dark:text-white">Менің тесттерім</h2>
              {quizzes.length === 0 ? (
                <p className="text-xs text-slate-500">Әзірге тест жоқ.</p>
              ) : (
                quizzes.map((q) => (
                  <button
                    key={q.id}
                    type="button"
                    onClick={() => handleSelectQuiz(q.id)}
                    className={`w-full text-left p-2.5 rounded-lg border text-sm transition ${
                      selectedQuiz?.id === q.id
                        ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-950/40"
                        : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/50"
                    }`}
                  >
                    <div className="font-medium">{q.title}</div>
                    <div className="text-xs text-slate-500">
                      {q.is_published ? "Жарияланған" : "Жоба (draft)"}
                    </div>
                  </button>
                ))
              )}
            </div>
          </div>

          {/* Оң баған: AI генерация + «Тексердім, сақтау» */}
          <div className="md:col-span-2 space-y-4">
            {!selectedQuiz ? (
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 text-sm text-slate-500">
                AI сұрақтар құрастыру үшін сол жақтан тест таңдаңыз немесе жаңасын құрыңыз.
              </div>
            ) : (
              <>
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 space-y-4">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                      {selectedQuiz.title}
                    </h2>
                    {!selectedQuiz.is_published && draftQuestions.length > 0 && (
                      <button
                        type="button"
                        onClick={handlePublishQuiz}
                        className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white"
                      >
                        Тестті жариялау
                      </button>
                    )}
                  </div>

                  {/* AI сұрақ генерациясы */}
                  {!selectedQuiz.is_published && (
                    <form onSubmit={handleGenerateAI} className="space-y-3 pt-2 border-t border-slate-200 dark:border-slate-800">
                      <h3 className="text-sm font-semibold">AI сұрақ ұсынысы</h3>
                      <div className="grid sm:grid-cols-4 gap-3">
                        <input
                          type="text"
                          required
                          minLength={2}
                          maxLength={200}
                          placeholder="Сабақ тақырыбы (2–200 таңба)"
                          value={aiTopic}
                          onChange={(e) => setAiTopic(e.target.value)}
                          className="sm:col-span-3 px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
                        />
                        <input
                          type="number"
                          min={1}
                          max={10}
                          value={aiCount}
                          onChange={(e) => setAiCount(Number(e.target.value))}
                          className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
                        />
                      </div>

                      <button
                        type="submit"
                        disabled={aiLoading}
                        className="px-4 py-2 text-sm font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white"
                      >
                        {aiLoading ? "Ойлануда..." : "AI сұрақтарды құрастыру"}
                      </button>
                    </form>
                  )}

                  {/* source және warning КӨРІНЕДІ */}
                  {aiSource && (
                    <div className="space-y-2">
                      <div className="text-xs font-medium text-slate-600 dark:text-slate-300">
                        Дереккөз (source):{" "}
                        <span className="px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800 font-mono">
                          {aiSource}
                        </span>
                      </div>
                      {aiWarning && (
                        <div
                          role="status"
                          className="p-3 rounded-lg bg-amber-50 dark:bg-amber-950/50 border border-amber-300 dark:border-amber-700 text-amber-800 dark:text-amber-200 text-sm"
                        >
                          <strong>Ескерту (warning):</strong> {aiWarning}
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* Сұрақтарды тексеру және сақтау */}
                <div className="space-y-3">
                  {draftQuestions.map((q, idx) => (
                    <div
                      key={q.id}
                      className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 space-y-3"
                    >
                      <div className="text-xs font-semibold text-slate-500">
                        Сұрақ #{idx + 1}
                      </div>
                      <input
                        type="text"
                        value={q.prompt}
                        disabled={selectedQuiz.is_published}
                        onChange={(e) =>
                          updateDraftField(q.id, (item) => ({ ...item, prompt: e.target.value }))
                        }
                        className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
                      />
                      <div className="space-y-2">
                        {q.options.map((opt, optIdx) => (
                          <div key={optIdx} className="flex items-center gap-2">
                            <input
                              type="radio"
                              name={`correct-${q.id}`}
                              disabled={selectedQuiz.is_published}
                              checked={(q.correct_index ?? 0) === optIdx}
                              onChange={() =>
                                updateDraftField(q.id, (item) => ({
                                  ...item,
                                  correct_index: optIdx,
                                }))
                              }
                            />
                            <input
                              type="text"
                              value={opt}
                              disabled={selectedQuiz.is_published}
                              onChange={(e) =>
                                updateDraftField(q.id, (item) => {
                                  const nextOpts = [...item.options];
                                  nextOpts[optIdx] = e.target.value;
                                  return { ...item, options: nextOpts };
                                })
                              }
                              className="flex-1 px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
                            />
                          </div>
                        ))}
                      </div>
                      {!selectedQuiz.is_published && (
                        <button
                          type="button"
                          onClick={() => handleVerifyAndSave(q)}
                          className="px-4 py-1.5 text-sm font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white"
                        >
                          Тексердім, сақтау
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      ) : (
        /* Рөлге қарай экран: Студент (AI батырмасы ЖОҚ) */
        <div className="grid md:grid-cols-3 gap-6">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 space-y-2">
            <h2 className="font-semibold text-slate-900 dark:text-white">Қолжетімді тесттер</h2>
            {quizzes.length === 0 ? (
              <p className="text-xs text-slate-500">Жарияланған тесттер жоқ.</p>
            ) : (
              quizzes.map((q) => (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => handleSelectQuiz(q.id)}
                  className={`w-full text-left p-2.5 rounded-lg border text-sm ${
                    selectedQuiz?.id === q.id
                      ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-950/40"
                      : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/50"
                  }`}
                >
                  <div className="font-medium">{q.title}</div>
                  <div className="text-xs text-slate-500">{q.topic}</div>
                </button>
              ))
            )}
          </div>

          <div className="md:col-span-2">
            {!selectedQuiz ? (
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 text-sm text-slate-500">
                Тапсыру үшін сол жақтан тест таңдаңыз.
              </div>
            ) : (
              <form
                onSubmit={handleSubmitAttempt}
                className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 space-y-4"
              >
                <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                  {selectedQuiz.title}
                </h2>
                {selectedQuiz.questions.map((q, idx) => (
                  <div key={q.id} className="space-y-2 pb-3 border-b border-slate-200 dark:border-slate-800">
                    <div className="font-medium text-sm">
                      {idx + 1}. {q.prompt}
                    </div>
                    {q.options.map((opt, optIdx) => (
                      <label key={optIdx} className="flex items-center gap-2 text-sm cursor-pointer">
                        <input
                          type="radio"
                          name={`student-q-${q.id}`}
                          checked={(answers[q.id] ?? 0) === optIdx}
                          onChange={() => setAnswers((prev) => ({ ...prev, [q.id]: optIdx }))}
                        />
                        <span>{opt}</span>
                      </label>
                    ))}
                  </div>
                ))}
                <button
                  type="submit"
                  className="px-5 py-2 text-sm font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white"
                >
                  Тестті тапсыру
                </button>

                {attemptResult && (
                  <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200 text-sm">
                    Нәтиже: <strong>{attemptResult.score} / {attemptResult.total}</strong>
                  </div>
                )}
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
