import React, { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { GraduationCap, Pencil, Trash2, Save } from "lucide-react";

const errMsg = (e, f) => e?.response?.data?.detail || f;

function RuleRow({ r, onChanged }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(r.rule);
  const [about, setAbout] = useState(r.about || "");
  const patch = async (body, okMsg) => {
    try {
      await api.patch(`/ai-learning/rules/${r.id}`, body);
      if (okMsg) toast.success(okMsg);
      setEditing(false);
      onChanged();
    } catch (e) {
      toast.error(errMsg(e, "Could not save"));
    }
  };
  const remove = async () => {
    if (!window.confirm("Delete this rule? The AI will stop following it.")) return;
    try {
      await api.delete(`/ai-learning/rules/${r.id}`);
      toast.success("Rule deleted");
      onChanged();
    } catch (e) {
      toast.error(errMsg(e, "Could not delete"));
    }
  };
  if (editing) {
    return (
      <div className="rounded-sm border border-violet-200 bg-white p-2.5 space-y-2" data-testid={`teach-ai-rule-edit-${r.id}`}>
        <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} className="text-sm rounded-sm" data-testid={`teach-ai-rule-input-${r.id}`} />
        <Input value={about} onChange={(e) => setAbout(e.target.value)} placeholder="About (optional)" className="h-8 text-sm rounded-sm" data-testid={`teach-ai-rule-about-input-${r.id}`} />
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="outline" className="rounded-sm" onClick={() => setEditing(false)} data-testid={`teach-ai-rule-cancel-btn-${r.id}`}>Cancel</Button>
          <Button size="sm" className="rounded-sm bg-violet-600 hover:bg-violet-700 text-white" disabled={!text.trim()} onClick={() => patch({ rule: text, about }, "Rule updated")} data-testid={`teach-ai-rule-save-btn-${r.id}`}>Save</Button>
        </div>
      </div>
    );
  }
  return (
    <div className={`rounded-sm border p-2.5 flex items-start gap-2 ${r.active ? "border-violet-200 bg-white" : "border-slate-200 bg-slate-50 opacity-70"}`} data-testid={`teach-ai-rule-${r.id}`}>
      <div className="flex-1 min-w-0">
        <div className="text-sm text-slate-800 whitespace-pre-wrap" data-testid={`teach-ai-rule-text-${r.id}`}>{r.rule}</div>
        <div className="mt-1 flex flex-wrap gap-1.5 text-[11px] text-slate-500">
          <span className="rounded-sm bg-violet-100 px-1.5 py-0.5 text-violet-700">{r.about || "General"}</span>
          <span>{r.source === "chat" ? "taught in AI chat" : "added here"}</span>
          {!r.active && <span className="text-amber-700">paused</span>}
        </div>
      </div>
      <Switch checked={!!r.active} onCheckedChange={(v) => patch({ active: v }, v ? "Rule turned on" : "Rule paused")} data-testid={`teach-ai-rule-toggle-${r.id}`} />
      <Button size="sm" variant="outline" className="h-8 rounded-sm" onClick={() => setEditing(true)} data-testid={`teach-ai-rule-edit-btn-${r.id}`}><Pencil className="w-3.5 h-3.5" /></Button>
      <Button size="sm" variant="outline" className="h-8 rounded-sm text-red-600 border-red-200 hover:bg-red-50" onClick={remove} data-testid={`teach-ai-rule-delete-btn-${r.id}`}><Trash2 className="w-3.5 h-3.5" /></Button>
    </div>
  );
}

export default function TeachAI() {
  const [rules, setRules] = useState([]);
  const [text, setText] = useState("");
  const [about, setAbout] = useState("");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/ai-learning/rules");
      setRules(Array.isArray(data) ? data : []);
    } catch {
      setRules([]);
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const add = async () => {
    setSaving(true);
    try {
      await api.post("/ai-learning/rules", { rule: text, about });
      toast.success("Saved — AI will follow this before every action");
      setText("");
      setAbout("");
      load();
    } catch (e) {
      toast.error(errMsg(e, "Could not save"));
    } finally {
      setSaving(false);
    }
  };

  const activeCount = rules.filter((r) => r.active).length;
  return (
    <section className="rounded-sm border border-violet-200 bg-violet-50/40 p-3 sm:p-4" data-testid="teach-ai-section">
      <h2 className="text-base font-bold text-slate-900 inline-flex items-center gap-2">
        <GraduationCap className="w-5 h-5 text-violet-600" /> Teach the AI — AI को समझाएँ
      </h2>
      <p className="text-xs text-slate-500 mt-0.5">
        Write anything in English or Hindi — about a party, an item, orders, dispatch or how to work. The AI reads every
        active rule before creating an order or doing any work, and acts as you taught. You can also teach it in the AI chat
        ("yaad rakhna…", "hamesha…").
      </p>
      <div className="mt-2 space-y-2">
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={3}
          placeholder="e.g. Order banane se pehle hamesha party ka rate confirm karo / Always ask the transport before creating an order"
          className="text-sm rounded-sm bg-white"
          data-testid="teach-ai-input"
        />
        <div className="flex flex-wrap gap-2">
          <Input value={about} onChange={(e) => setAbout(e.target.value)} placeholder="About (optional): party name, item, orders…" className="flex-1 min-w-[200px] h-9 text-sm rounded-sm bg-white" data-testid="teach-ai-about-input" />
          <Button className="rounded-sm bg-violet-600 hover:bg-violet-700 text-white" disabled={saving || !text.trim()} onClick={add} data-testid="teach-ai-save-btn">
            <Save className="w-4 h-4 mr-1" /> {saving ? "Saving…" : "Teach AI"}
          </Button>
        </div>
      </div>
      <div className="mt-3 text-xs text-slate-600" data-testid="teach-ai-count">
        {rules.length} rule{rules.length === 1 ? "" : "s"} · {activeCount} active
      </div>
      <div className="mt-2 space-y-2">
        {rules.map((r) => <RuleRow key={r.id} r={r} onChanged={load} />)}
      </div>
    </section>
  );
}
