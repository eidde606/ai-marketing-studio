const blockedFetch: typeof fetch = async () => {
  throw new Error("Unexpected network request in frontend tests; mock fetch.");
};

globalThis.fetch = blockedFetch;
