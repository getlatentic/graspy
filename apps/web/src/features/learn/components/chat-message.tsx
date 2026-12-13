import { Children, isValidElement, type ReactNode } from "react";
import { AlertCircle } from "lucide-react";
import ReactMarkdown, { type Components } from "react-markdown";
import "katex/dist/katex.min.css";
import "katex/dist/contrib/mhchem.mjs";
import { processLatex } from "@/lib/latex";
import type { ChatMessage } from "@/lib/chat-db";
import { useI18n } from "@/lib/i18n-context";
import { SproutMark } from "@/components/brand/logo";
import { CodeBlock } from "@/components/code-block/code-block";
import { fenceLanguage } from "@/components/code-block/fence-language";
import { SignInNudge } from "@/features/account/components/sign-in-nudge";
import { AppNote } from "@/features/learn/components/app-note";
import {
  MARKDOWN_REHYPE_PLUGINS,
  MARKDOWN_REMARK_PLUGINS,
} from "@/features/learn/lib/markdown-plugins";

const heading = ({ children }: { children?: ReactNode }) => (
  <p className="font-semibold">{children}</p>
);

const CODE_BLOCK =
  "overflow-x-auto rounded-control bg-raised p-3 font-mono text-sm leading-6";

function FencedCode({ children }: { children?: ReactNode }) {
  const fence = Children.toArray(children)[0];
  if (!isValidElement<{ className?: string; children?: ReactNode }>(fence)) {
    return (
      <pre dir="ltr" className={CODE_BLOCK}>
        {children}
      </pre>
    );
  }
  const code = fence.props.children;
  if (typeof code !== "string") {
    return (
      <pre dir="ltr" className={CODE_BLOCK}>
        <code>{code}</code>
      </pre>
    );
  }
  return (
    <CodeBlock
      code={code}
      language={fenceLanguage(fence.props.className)}
      className={CODE_BLOCK}
    />
  );
}

const REPLY: Components = {
  // Scrolls in its own box rather than stretching the reply past a phone's screen.
  table: ({ children }) => (
    <div className="overflow-x-auto rounded-control border border-line">
      <table className="w-full border-collapse text-sm leading-6">
        {children}
      </table>
    </div>
  ),
  th: ({ children }) => (
    <th className="min-w-32 border-b border-line bg-raised px-3 py-2 text-start align-bottom font-semibold">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="min-w-32 border-b border-line px-3 py-2 text-start align-top">
      {children}
    </td>
  ),
  h1: heading,
  h2: heading,
  h3: heading,
  h4: heading,
  ul: ({ children }) => (
    <ul className="list-disc space-y-1 ps-5">{children}</ul>
  ),
  ol: ({ children }) => <ol className="reply-steps space-y-3">{children}</ol>,
  strong: ({ children }) => (
    <strong className="font-semibold">{children}</strong>
  ),
  a: ({ children, href }) => (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="text-accent-ink underline underline-offset-2"
    >
      {children}
    </a>
  ),
  // A fenced block is a `pre` holding one `code`. It is set as monospace text, in
  // token colours when the fence names a language. Only code inside a sentence is a pill.
  pre: FencedCode,
  code: ({ children }) => (
    <code className="rounded bg-raised px-1 py-0.5 font-mono text-sm">
      {children}
    </code>
  ),
};

export function FailureNote({ text }: { text: string }) {
  return (
    <p
      role="alert"
      className="flex items-start gap-2 text-sm text-danger"
      dir="auto"
    >
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      {text}
    </p>
  );
}

export function ChatMessageItem({ message }: { message: ChatMessage }) {
  if (message.type === "complete") return <AppNote message={message} />;
  if (message.type === "error") {
    return (
      <div className="space-y-3">
        <FailureNote text={message.content} />
        {message.metadata?.signInOffer === "continue" && <SignInNudge />}
      </div>
    );
  }
  if (message.sender === "user") {
    return (
      <div className="flex justify-end">
        <p
          dir="auto"
          className="max-w-5/6 whitespace-pre-wrap wrap-anywhere rounded-2xl rounded-ee-md bg-accent-soft px-4 py-2.5 text-base text-ink lg:text-sm"
        >
          {message.content}
        </p>
      </div>
    );
  }
  return <TutorReply content={message.content} />;
}

function TutorReply({ content }: { content: string }) {
  return (
    <div className="space-y-2">
      <TutorName />
      <div
        dir="auto"
        data-reveal
        className="space-y-3 wrap-anywhere text-base leading-7 text-ink lg:text-sm lg:leading-6"
      >
        <ReactMarkdown
          remarkPlugins={MARKDOWN_REMARK_PLUGINS}
          rehypePlugins={MARKDOWN_REHYPE_PLUGINS}
          components={REPLY}
        >
          {processLatex(content)}
        </ReactMarkdown>
      </div>
    </div>
  );
}

function TutorName() {
  const { t } = useI18n();
  return (
    <p className="flex items-center gap-2 text-xs font-semibold text-muted">
      <SproutMark className="h-4" />
      {t("chat.aiTutorTitle")}
    </p>
  );
}
