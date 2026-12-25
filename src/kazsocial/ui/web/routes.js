// Every screen: its address, its entry in kazsocial.ui.pages, and what draws it.
// The server serves these addresses (api/web.py); a test compares the two lists.

import {
  acceptInvitation, chooseOrganisation, forgot, resetPassword, signIn, twoStep,
} from "./pages/auth.js";
import { chatApps, notifications, profile, security } from "./pages/account.js";
import { approval, approvals } from "./pages/approvals.js";
import { home } from "./pages/home.js";
import { draft, drafts } from "./pages/drafts.js";
import { conversation, inbox } from "./pages/inbox.js";
import { numbers } from "./pages/numbers.js";
import { alerts, health } from "./pages/operations.js";
import { stopPage } from "./pages/stop.js";

export const ROUTES = [
  { path: "/", page: "dashboard", title: "page.home", access: "member", menu: true, render: home },

  // --- home's neighbours: inbox, approvals, stop all, my account ---
  { path: "/inbox", page: "inbox", title: "page.inbox", access: "member", menu: true,
    probe: "/v1/inbox?limit=1", render: inbox },
  { path: "/inbox/{id}", page: "conversation", title: "page.conversation", access: "member",
    render: conversation },
  { path: "/approvals", page: "approvals", title: "page.approvals", access: "member", menu: true,
    probe: "/v1/approval-requests?limit=1", render: approvals },
  { path: "/approvals/{id}", page: "approval", title: "page.approval", access: "member",
    render: approval },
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

  // --- signing in ---
  { path: "/sign-in", page: "sign_in", title: "page.sign_in", access: "public", render: signIn },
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
