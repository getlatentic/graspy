/** A note that cannot be written is logged and the change it reports still stands. */
export function safeNote<Args extends unknown[]>(
  write: (...args: Args) => void | Promise<void>,
): (...args: Args) => Promise<void> {
  return async (...args) => {
    try {
      await write(...args);
    } catch (error) {
      console.error("Writing a note to the chat failed:", error);
    }
  };
}
