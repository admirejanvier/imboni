"use client";

import { useState } from "react";

import { Alert, Badge, Button, Card, ErrorBox, Field, Input, Loading, PageHeader, Select, Table, Textarea, fmtDate, label, useAction } from "@/components/ui";
import { api, type Page } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useApi } from "@/lib/useApi";

type Meeting = { id: string; meeting_type: string; title: string; scheduled_for: string; location: string; status: string; area: string;
  attendance_summary: { recorded: number; present: number } };
type Project = { id: string; name: string; status: string; progress_percent: number; area: string; start_date: string | null; end_date: string | null };

export default function CommunityPage() {
  const { can, primary } = useSession();
  const meetings = useApi<Page<Meeting>>("community/meetings/");
  const projects = useApi<Page<Project>>("community/projects/");
  const [notice, setNotice] = useState<string | null>(null);
  const unitCode = primary?.scope.code ?? "";
  const [schedule, scheduling, schedErr] = useAction(async (f: FormData) => {
    const body = Object.fromEntries(f);
    await api("community/meetings/", { body: { ...body, scheduled_for: new Date(String(body.scheduled_for)).toISOString() } });
    setNotice("Meeting scheduled.");
  }, () => meetings.reload());
  const [createProject, creating, projErr] = useAction(async (f: FormData) => {
    await api("community/projects/", { body: Object.fromEntries(f) });
    setNotice("Project created.");
  }, () => projects.reload());
  const [progress, saving, progErr] = useAction(async (id: string, value: number) => {
    await api(`community/projects/${id}/progress/`, { body: { progress_percent: value, note: `Progress updated to ${value}%` } });
  }, () => projects.reload());

  return (
    <>
      <PageHeader title="Meetings & projects" subtitle="Community assemblies, Umuganda and local development projects in and around your area." />
      {notice && <div className="mb-4"><Alert tone="success">{notice}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card title="Meetings">
            <ErrorBox error={meetings.error} />
            {meetings.loading ? <Loading /> : (
              <Table rows={meetings.data?.results ?? []} empty="No meetings." columns={[
                { key: "t", header: "Meeting", render: (m) => <><div className="font-medium">{m.title}</div><div className="text-xs text-muted">{label(m.meeting_type)}</div></> },
                { key: "w", header: "When", render: (m) => fmtDate(m.scheduled_for, true) },
                { key: "a", header: "Area", render: (m) => m.area },
                { key: "s", header: "Status", render: (m) => <Badge value={m.status} /> },
                { key: "p", header: "Attendance", render: (m) => m.attendance_summary.recorded ? `${m.attendance_summary.present}/${m.attendance_summary.recorded}` : "—" },
              ]} />
            )}
          </Card>
          <Card title="Projects">
            <ErrorBox error={projects.error ?? progErr} />
            {projects.loading ? <Loading /> : (
              <Table rows={projects.data?.results ?? []} empty="No projects." columns={[
                { key: "n", header: "Project", render: (p) => <span className="font-medium">{p.name}</span> },
                { key: "a", header: "Area", render: (p) => p.area },
                { key: "s", header: "Status", render: (p) => <Badge value={p.status} /> },
                { key: "g", header: "Progress", render: (p) => (
                  <div className="flex items-center gap-2">
                    <div className="h-2 w-24 overflow-hidden rounded-full bg-surface-2"><div className="h-full bg-accent" style={{ width: `${p.progress_percent}%` }} /></div>
                    <span className="text-xs tabular-nums">{p.progress_percent}%</span>
                  </div>) },
                { key: "x", header: "", render: (p) => can("community.manage") && p.progress_percent < 100 && (
                  <Button variant="ghost" className="!px-2 !py-1 text-xs" disabled={saving}
                          onClick={() => progress(p.id, Math.min(100, p.progress_percent + 25))}>+25%</Button>) },
              ]} />
            )}
          </Card>
        </div>
        {can("community.manage") && (
          <div className="space-y-4">
            <Card title="Schedule a meeting">
              <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); schedule(new FormData(e.currentTarget)); }}>
                <ErrorBox error={schedErr} />
                <Field label="Type"><Select name="meeting_type" options={[{ value: "inteko_rusange", label: "Community assembly (Inteko)" }, { value: "umuganda", label: "Umuganda" }, { value: "other", label: "Other" }]} /></Field>
                <Field label="Title"><Input name="title" required /></Field>
                <Field label="Date and time"><Input name="scheduled_for" type="datetime-local" required /></Field>
                <Field label="Location"><Input name="location" required /></Field>
                <Field label="Unit code" hint="Your own area by default"><Input name="unit_code" defaultValue={unitCode} required /></Field>
                <Field label="Agenda"><Textarea name="agenda" /></Field>
                <Button disabled={scheduling}>Schedule</Button>
              </form>
            </Card>
            <Card title="New project">
              <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); createProject(new FormData(e.currentTarget)); }}>
                <ErrorBox error={projErr} />
                <Field label="Name"><Input name="name" required /></Field>
                <Field label="Unit code"><Input name="unit_code" defaultValue={unitCode} required /></Field>
                <Field label="Description"><Textarea name="description" /></Field>
                <Button disabled={creating}>Create</Button>
              </form>
            </Card>
          </div>
        )}
      </div>
    </>
  );
}
