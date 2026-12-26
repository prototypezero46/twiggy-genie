import type { Chat } from "@/lib/types";

const day = (date: string) => new Date(date).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

/** The user's saved chats, the last used one first. */
export function ChatList({ chats, current, disabled, onOpen }: {
  chats: Chat[];
  /** The id of the chat that is open now. */
  current: string;
  disabled: boolean;
  onOpen: (id: string) => void;
}) {
  return (
    <nav aria-label="Your chats">
      <h2 className="font-display text-xl font-bold">Your chats</h2>
      {chats.length === 0 && <p className="mt-2 text-quiet">Chats you start are saved here.</p>}
      <ul className="mt-3 -mx-2 space-y-1">
        {chats.map((chat) => (
          <li key={chat.id}>
            <button
              className={`flex w-full cursor-pointer items-baseline gap-3 rounded-lg px-2 py-2 text-left hover:underline disabled:cursor-default ${chat.id === current ? "bg-leaf-soft font-semibold" : ""}`}
              disabled={disabled} aria-current={chat.id === current || undefined} title={chat.title} onClick={() => onOpen(chat.id)}
            >
              <span className="min-w-0 flex-1 truncate">{chat.title}</span>
              <span className="shrink-0 text-sm font-normal text-quiet">{day(chat.updated_at)}</span>
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
