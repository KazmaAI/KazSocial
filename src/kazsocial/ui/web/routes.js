// Every screen: its address, its entry in kazsocial.ui.pages, and what draws it.
// The server serves these addresses (api/web.py); a test compares the two lists.

import {
  acceptInvitation, chooseOrganisation, forgot, resetPassword, signIn, twoStep,
} from "./pages/auth.js";
import { signUp } from "./pages/signup.js";
import { chatApps, notifications, profile, security } from "./pages/account.js";
import { approval, approvals } from "./pages/approvals.js";
import { home } from "./pages/home.js";
import { draft, drafts } from "./pages/drafts.js";
import { conversation, inbox } from "./pages/inbox.js";
import { numbers } from "./pages/numbers.js";
import { alerts, health } from "./pages/operations.js";
import { stopPage } from "./pages/stop.js";
import { audience, person } from "./pages/audience.js";
import { memory } from "./pages/memory.js";
import { accounts } from "./pages/accounts.js";
import { chat } from "./pages/chat.js";
import { models } from "./pages/models.js";
import { knowledge } from "./pages/knowledge.js";
import { answers } from "./pages/answers.js";
import { outcomes } from "./pages/outcomes.js";
import { policies } from "./pages/policies.js";
import { agentRun, agentRuns } from "./pages/agentRuns.js";
import { voice } from "./pages/voice.js";
import { rules } from "./pages/rules.js";
import { members, invitations, workspaces, settings, apiKeys } from "./pages/organisation.js";
import { privacy, audit } from "./pages/privacy.js";
import { setup, setupDone } from "./pages/setup.js";
import { calendar } from "./pages/calendar.js";
import { compose } from "./pages/compose.js";
import { published } from "./pages/published.js";

export const ROUTES = [
  { path: "/", page: "dashboard", title: "page.home", access: "member", menu: true, render: home },
  // The first use. Its entry goes away when all is set up and started.
  { path: "/onboarding", page: "onboarding", title: "page.setup", access: "member", menu: true,
    probe: "/v1/setup", gone: setupDone, render: setup },

  // --- home's neighbours: inbox, approvals, stop all, my account ---
  { path: "/inbox", page: "inbox", title: "page.inbox", access: "member", menu: true,
    probe: "/v1/inbox?limit=1", render: inbox },
  { path: "/inbox/{id}", page: "conversation", title: "page.conversation", access: "member",
    render: conversation },
  { path: "/audience", page: "audience", title: "page.audience", access: "member", menu: true,
    probe: "/v1/audience", render: audience },
  { path: "/audience/{id}", page: "person", title: "page.person", access: "member", render: person },
  { path: "/memory", page: "memory", title: "page.memory", access: "member", menu: true,
    probe: "/v1/memory/facts", render: memory },
  { path: "/approvals", page: "approvals", title: "page.approvals", access: "member", menu: true,
    probe: "/v1/approval-requests?limit=1", render: approvals },
  { path: "/approvals/{id}", page: "approval", title: "page.approval", access: "member",
    render: approval },
  { path: "/compose", page: "compose", title: "page.compose", access: "member", menu: true,
    probe: "/v1/x-accounts", render: compose },
  { path: "/calendar", page: "calendar", title: "page.calendar", access: "member", menu: true,
    probe: "/v1/x-accounts", render: calendar },
  { path: "/published", page: "published", title: "page.published", access: "member", menu: true,
    probe: "/v1/x-accounts", render: published },
  { path: "/drafts", page: "drafts", title: "page.drafts", access: "member", menu: true,
    probe: "/v1/x-accounts", render: drafts },
  { path: "/drafts/{id}", page: "draft", title: "page.draft", access: "member", render: draft },
  { path: "/analytics", page: "analytics", title: "page.numbers", access: "member", menu: true,
    probe: "/v1/analytics", render: numbers },
  { path: "/operations/health", page: "health", title: "page.health", access: "member",
    menu: true, probe: "/v1/health/checks", render: health },
  { path: "/operations/alerts", page: "alerts", title: "page.alerts", access: "member",
    menu: true, probe: "/v1/alerts", render: alerts },
  { path: "/stop-all", page: "stop_all", title: "page.stop", access: "member", menu: true,
    probe: "/v1/kill-switches", render: stopPage },
  { path: "/me", page: "my_profile", title: "page.account", access: "member", menu: true,
    probe: "/v1/me", render: profile },
  { path: "/me/security", page: "my_security", title: "account.security", access: "member",
    render: security },
  { path: "/me/chat-apps", page: "my_chat_apps", title: "account.chat_apps", access: "member",
    render: chatApps },
  { path: "/me/notifications", page: "my_notifications", title: "account.notices",
    access: "member", render: notifications },

  // --- what a person watches: unknown outcomes, approval policies, the agent's runs ---
  { path: "/operations/outcomes", page: "outcomes", title: "page.outcomes", access: "member",
    menu: true, probe: "/v1/effects?state=unknown", render: outcomes },
  { path: "/governance/approval-policies", page: "approval_policies",
    title: "page.approval_policies", access: "member", menu: true,
    probe: "/v1/approval-policies?limit=1", render: policies },
  { path: "/agent/runs", page: "agent_runs", title: "page.agent_runs", access: "member",
    menu: true, probe: "/v1/agent/runs?limit=1", render: agentRuns },
  { path: "/agent/runs/{id}", page: "agent_run", title: "page.agent_run", access: "member",
    render: agentRun },

  // --- the organisation and its rules ---
  { path: "/network-accounts", page: "network_accounts", title: "page.accounts", access: "member", menu: true,
    probe: "/v1/x-accounts", render: accounts },
  { path: "/channels", page: "channels", title: "page.chat_apps", access: "member", menu: true,
    probe: "/v1/channels", render: chat },
  { path: "/models", page: "models", title: "page.models", access: "member", menu: true,
    probe: "/v1/models/providers", render: models },
  { path: "/knowledge", page: "knowledge", title: "page.knowledge", access: "member", menu: true,
    probe: "/v1/knowledge/collections", render: knowledge },
  { path: "/knowledge/approved-answers", page: "approved_answers", title: "answers.title",
    access: "member", menu: true, probe: "/v1/knowledge/approved-answers?limit=1", render: answers },
  { path: "/behaviour/personas", page: "personas", title: "page.voice", access: "member", menu: true,
    probe: "/v1/personas", render: voice },
  { path: "/behaviour/rules", page: "behaviour_rules", title: "page.rules", access: "member", menu: true,
    probe: "/v1/approval-policies", render: rules },
  { path: "/members", page: "members", title: "page.members", access: "member", menu: true,
    probe: "/v1/members", render: members },
  { path: "/members/invitations", page: "invitations", title: "page.invitations", access: "member", menu: true,
    probe: "/v1/invitations", render: invitations },
  { path: "/workspaces", page: "workspaces", title: "page.workspaces", access: "member", menu: true,
    probe: "/v1/workspaces", render: workspaces },
  { path: "/settings", page: "settings", title: "page.settings", access: "member", menu: true,
    probe: "/v1/settings", render: settings },
  { path: "/settings/api-keys", page: "api_keys", title: "page.api_keys", access: "member", menu: true,
    probe: "/v1/api-keys", render: apiKeys },
  { path: "/privacy", page: "privacy", title: "page.privacy", access: "member", menu: true,
    probe: "/v1/privacy/requests", render: privacy },
  { path: "/governance/audit-log", page: "audit_log", title: "page.audit", access: "member", menu: true,
    probe: "/v1/audit-log", render: audit },

  // --- signing in ---
  { path: "/sign-in", page: "sign_in", title: "page.sign_in", access: "public", render: signIn },
  { path: "/sign-up", page: "sign_up", title: "page.sign_up", access: "public", render: signUp },
  { path: "/sign-in/two-step", page: "two_step", title: "page.two_step", access: "public",
    render: twoStep },
  { path: "/sign-in/forgot", page: "forgot_password", title: "page.forgot", access: "public",
    render: forgot },
  { path: "/reset-password", page: "reset_password", title: "page.reset", access: "public",
    render: resetPassword },
  { path: "/accept-invitation", page: "invitation", title: "page.invitation", access: "public",
    render: acceptInvitation },
  { path: "/organisations", page: "choose_organisation", title: "page.organisations",
    access: "signed_in", render: chooseOrganisation },
];
