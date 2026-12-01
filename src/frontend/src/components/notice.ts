import { createContext, useContext, useEffect } from "react";

export const DISCLAIMER = "Not investment advice. A miss is not an accusation of bad faith.";

/** The API's `notice` (data scope plus the required wording): the footer shows it once a page has loaded it. */
export const NoticeContext = createContext<(n: string) => void>(() => {});

export function useNotice(notice: string | undefined): void {
  const set = useContext(NoticeContext);
  useEffect(() => {
    if (notice) set(notice);
  }, [notice, set]);
}
