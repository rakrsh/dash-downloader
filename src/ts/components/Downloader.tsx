import type { DownloaderProps } from "../types";
import { useStreamDownloader } from "../hooks/useStreamDownloader";

declare const React: typeof import("react");

export function Downloader(props: DownloaderProps): React.ReactElement | null {
  useStreamDownloader(props);
  return null;
}
