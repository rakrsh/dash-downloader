import type { DownloadDescriptor, DownloaderProps } from "../types";

declare const React: typeof import("react");

interface StreamState {
  startedAt: number;
  lastReportedAt: number;
}

function emit(setProps: DownloaderProps["setProps"], props: Partial<DownloaderProps>): void {
  setProps?.(props);
}

async function fetchWithRetry(url: string, signal: AbortSignal): Promise<Response> {
  let lastError: unknown;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const response = await fetch(url, { signal });
      if (response.ok || response.status < 500 || attempt === 2) {
        return response;
      }
      await response.body?.cancel();
      lastError = new Error(`Download failed with HTTP ${response.status}`);
    } catch (error) {
      if (signal.aborted || attempt === 2) {
        throw error;
      }
      lastError = error;
    }
    await new Promise((resolve) => window.setTimeout(resolve, 200 * 2 ** attempt));
  }
  throw lastError instanceof Error ? lastError : new Error("Download failed");
}

function triggerBlobDownload(chunks: BlobPart[], filename: string): void {
  const objectUrl = URL.createObjectURL(new Blob(chunks));
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename;
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
}

function triggerNativeDownload(descriptor: DownloadDescriptor): void {
  const anchor = document.createElement("a");
  anchor.href = descriptor.url;
  anchor.download = descriptor.filename;
  anchor.rel = "noopener";
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
}

export function useStreamDownloader(props: DownloaderProps): void {
  const controllerRef = React.useRef<AbortController | null>(null);
  const requestIdRef = React.useRef<string | null>(null);
  const abortCountRef = React.useRef(props.abort_count ?? 0);

  const setPropsRef = React.useRef(props.setProps);
  setPropsRef.current = props.setProps;

  React.useEffect(() => {
    if ((props.abort_count ?? 0) !== abortCountRef.current) {
      abortCountRef.current = props.abort_count ?? 0;
      if (controllerRef.current && !controllerRef.current.signal.aborted) {
        controllerRef.current.abort();
        emit(setPropsRef.current, { status: "aborted", error: null });
      }
    }
  }, [props.abort_count]);

  React.useEffect(() => {
    const descriptor = props.download;
    if (!descriptor || !descriptor.request_id || requestIdRef.current === descriptor.request_id) {
      return;
    }
    requestIdRef.current = descriptor.request_id;
    const mode = descriptor.mode ?? props.mode ?? "auto";
    const useNative =
      mode === "native" ||
      (mode === "auto" &&
        descriptor.size_bytes != null &&
        descriptor.size_bytes > (props.auto_threshold_bytes ?? 50 * 1024 * 1024));

    if (useNative) {
      controllerRef.current = null;
      triggerNativeDownload(descriptor);
      emit(setPropsRef.current, {
        status: "completed",
        effective_mode: "native",
        progress_bytes: 0,
        total_bytes: null,
        speed_bps: 0,
        error: null,
      });
      return;
    }

    const controller = new AbortController();
    controllerRef.current = controller;
    let active = true;
    const progress: StreamState = {
      startedAt: performance.now(),
      lastReportedAt: 0,
    };
    emit(setPropsRef.current, {
      status: "pending",
      effective_mode: "stream",
      progress_bytes: 0,
      total_bytes: descriptor.size_bytes ?? null,
      speed_bps: 0,
      error: null,
    });

    void (async () => {
      try {
        const response = await fetchWithRetry(descriptor.url, controller.signal);
        if (!response.ok) {
          throw new Error(`Download failed with HTTP ${response.status}`);
        }
        const contentLength = response.headers.get("Content-Length");
        const headerLength = contentLength === null || contentLength.trim() === ""
          ? NaN
          : Number(contentLength);
        const total = Number.isFinite(headerLength) && headerLength >= 0
          ? headerLength
          : descriptor.size_bytes ?? null;
        const reader = response.body?.getReader();
        if (!reader) {
          const blob = await response.blob();
          if (!active) return;
          triggerBlobDownload([blob], descriptor.filename);
          controllerRef.current = null;
          emit(setPropsRef.current, {
            status: "completed",
            progress_bytes: blob.size,
            total_bytes: blob.size,
          });
          return;
        }
        const chunks: BlobPart[] = [];
        let received = 0;
        emit(setPropsRef.current, { status: "downloading", total_bytes: total });
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          chunks.push(value);
          received += value.byteLength;
          const now = performance.now();
          const elapsedSeconds = Math.max((now - progress.startedAt) / 1000, 0.001);
          const interval = props.progress_throttle_ms ?? 200;
          if (now - progress.lastReportedAt >= interval) {
            progress.lastReportedAt = now;
            emit(setPropsRef.current, {
              status: "downloading",
              progress_bytes: received,
              total_bytes: total,
              speed_bps: received / elapsedSeconds,
            });
          }
        }
        if (active) {
          triggerBlobDownload(chunks, descriptor.filename);
          controllerRef.current = null;
          emit(setPropsRef.current, {
            status: "completed",
            progress_bytes: received,
            total_bytes: total ?? received,
            speed_bps: received / Math.max((performance.now() - progress.startedAt) / 1000, 0.001),
          });
        }
      } catch (error) {
        if (!active) return;
        controllerRef.current = null;
        if (controller.signal.aborted) {
          emit(setPropsRef.current, { status: "aborted", error: null });
        } else {
          emit(setPropsRef.current, {
            status: "error",
            error: error instanceof Error ? error.message : "Download failed",
          });
        }
      }
    })();

    return () => {
      active = false;
      controller.abort();
      if (controllerRef.current === controller) controllerRef.current = null;
    };
  }, [props.download?.request_id]);
}
