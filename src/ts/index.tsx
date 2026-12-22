import { Downloader } from "./components/Downloader";

declare global {
  interface Window {
    dash_downloader?: {
      Downloader: typeof Downloader;
    };
  }
}

window.dash_downloader = { Downloader };
