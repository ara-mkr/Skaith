"use client";

import { useCallback, useEffect, useState } from "react";
import { api, post, type Ask, type Conversation } from "@/lib/api";

/** One conversation with Skaithbot, for the sidebar and for its own page. `onNew` hears the address of a new one. */
export function useChat(id: string | null, onNew: (id: string) => void) {
  const [convo, setConvo] = useState<Conversation | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const last = convo?.messages[convo.messages.length - 1];
  const working = last?.status === "working";

  useEffect(() => {
    setError("");
    if (!id) return setConvo(null);
    let live = true;
    api<Conversation>(`/copilot/${id}`)
      .then((c) => live && setConvo(c))
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [id]);

  useEffect(() => {
    if (!working || !convo) return;
    const timer = setInterval(() => {
      api<Conversation>(`/copilot/${convo.id}`)
        .then(setConvo)
        .catch(() => {});
    }, 500);
    return () => clearInterval(timer);
  }, [working, convo]);

  const send = useCallback(
    async (question: string) => {
      if (!question.trim()) return;
      setError("");
      try {
        const body: Ask = { text: question, conversation_id: id, replace: editing };
        const next = await post<Conversation>("/copilot/ask", body);
        setConvo(next);
        setText("");
        setEditing(false);
        if (!id) onNew(next.id);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not send that");
      }
    },
    [id, onNew, editing],
  );

  async function stop() {
    if (!convo) return;
    try {
      setConvo(await post<Conversation>(`/copilot/${convo.id}/stop`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not stop it");
    }
  }
  function edit() {
    const asked = convo?.messages.findLast((m) => m.role === "user");
    if (!asked) return;
    setText(asked.text);
    setEditing(true);
  }
  const clear = useCallback(() => {
    setText("");
    setEditing(false);
  }, []);

  return { convo, text, setText, error, editing, last, working, send, stop, edit, clear };
}
