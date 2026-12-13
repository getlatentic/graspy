import { redirect, type RouteObject } from "react-router";
import { lazyPage } from "@/app/page-chunks";
import { TRY_CHAT, TRY_PAGE } from "@/features/learn/lib/chat-targets";
import { readyToChat } from "@/features/learn/lib/start-chat";
import { currentAccount } from "@/lib/account/account-store";
import { rememberChat } from "@/lib/account/chat-return";

const WHO_IS_LEARNING = "/app/learners";

/** Readies the device to chat (a plan with no subjects, to which the chat adds what the learner
 * asks for) before the chat opens, whoever opens the page. An account that has not chosen a
 * learner is asked, and arrives here once it has. */
export async function readyTryChat() {
  const account = currentAccount();
  if (account && !account.learner) {
    rememberChat(TRY_PAGE);
    return redirect(WHO_IS_LEARNING);
  }
  return (await readyToChat()) ? null : redirect("/app");
}

/** The public shortlink: no onboarding and no sign-in. */
export const tryRoute: RouteObject = {
  path: TRY_CHAT,
  loader: () => redirect(TRY_PAGE),
};

/** The chat itself, inside the app, at an address that readies the device each time it opens. */
export const tryPage: RouteObject = {
  path: "try",
  lazy: lazyPage("learnLayout"),
  loader: readyTryChat,
  children: [{ index: true, lazy: lazyPage("tryChat") }],
};

/** Where the link was before /try was a page of its own: a chat remembered from then still lands. */
export const tryMoved: RouteObject = {
  path: "ask/try",
  loader: () => redirect(TRY_PAGE),
};
