import { useEffect, useRef, useState } from 'react';
import { ChangedFile } from '../../types/api';
import { DiffViewer } from './DiffViewer';

interface LazyDiffProps {
  id: string;
  ticketId: string;
  file: ChangedFile;
}

// Mounts the diff (and fetches it) only once it nears the viewport, so a PR
// with hundreds of files doesn't fire hundreds of requests up front.
export function LazyDiff({ id, ticketId, file }: LazyDiffProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(typeof IntersectionObserver === 'undefined');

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
        <DiffViewer ticketId={ticketId} file={file} />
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
