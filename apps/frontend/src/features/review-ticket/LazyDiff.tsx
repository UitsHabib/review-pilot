import { useEffect, useRef, useState } from 'react';
import { ChangedFile, Finding } from '../../types/api';
import { DiffFocus, DiffViewer } from './DiffViewer';

interface LazyDiffProps {
  id: string;
  ticketId: string;
  file: ChangedFile;
  focus?: DiffFocus | null;
  findings?: Finding[];
}

// Mounts the diff (and fetches it) only once it nears the viewport, so a PR
// with hundreds of files doesn't fire hundreds of requests up front.
export function LazyDiff({ id, ticketId, file, focus = null, findings }: LazyDiffProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(typeof IntersectionObserver === 'undefined');

  useEffect(() => {
    if (focus) setVisible(true);
  }, [focus]);

  useEffect(() => {
    const node = ref.current;
    if (visible || !node) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: '800px 0px' }
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [visible]);

  return (
    <div id={id} ref={ref} className="scroll-mt-4">
      {visible ? (
        <DiffViewer ticketId={ticketId} file={file} focus={focus} findings={findings} />
      ) : (
        <div className="border border-slate-300 rounded-md bg-[#f6f8fa] px-3 py-2 min-h-[120px]">
          <span className="font-mono text-sm font-semibold text-slate-900 break-all">
            {file.file_path}
          </span>
        </div>
      )}
    </div>
  );
}
