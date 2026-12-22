export type DownloadMode = "auto" | "stream" | "native";
export type DownloadStatus = "idle" | "pending" | "downloading" | "completed" | "aborted" | "error";

export interface DownloadDescriptor {
  url: string;
  filename: string;
  request_id: string;
  size_bytes?: number | null;
  mode?: DownloadMode;
}

export interface DownloaderProps {
  id: string;
  download?: DownloadDescriptor | null;
  mode?: DownloadMode;
  auto_threshold_bytes?: number;
  progress_throttle_ms?: number;
  abort_count?: number;
  status?: DownloadStatus;
  progress_bytes?: number;
  total_bytes?: number | null;
  speed_bps?: number;
  error?: string | null;
  setProps?: (props: Partial<DownloaderProps>) => void;
}
