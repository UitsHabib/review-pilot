import { Header } from './Header';
import { ReviewTicketList } from '../features/review-ticket/ReviewTicketList';

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col bg-page">
      <Header />
      <main className="mx-auto w-full max-w-[1920px] flex-1 px-4 pb-12 pt-6 sm:px-6 sm:pt-7">
        <ReviewTicketList />
      </main>
    </div>
  );
}
