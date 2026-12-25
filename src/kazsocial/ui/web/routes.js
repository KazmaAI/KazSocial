// Every screen: its address, its entry in kazsocial.ui.pages, and what draws it.
// The server serves these addresses (api/web.py); a test compares the two lists.

import {
  acceptInvitation, chooseOrganisation, forgot, resetPassword, signIn, twoStep,
} from "./pages/auth.js";
import { home } from "./pages/home.js";

export const ROUTES = [
  { path: "/", page: "dashboard", title: "page.home", access: "member", menu: true, render: home },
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
