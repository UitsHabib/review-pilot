import { Header } from './Header';
import { ReviewTicketList } from '../features/review-ticket/ReviewTicketList';

export function Layout() {
  return (
    <div className="flex flex-col min-h-screen bg-slate-50">
      <Header />
      <main className="flex-1 max-w-[1920px] mx-auto w-full px-4 sm:px-6 lg:px-8 py-8">
        <ReviewTicketList />
      </main>
      <footer className="bg-slate-100 border-t border-slate-200 py-4">
        <div className="max-w-[1920px] mx-auto px-4 sm:px-6 lg:px-8 text-center text-sm text-slate-600">
          <p>&copy; 2024 ReviewPilot. All rights reserved.</p>
        </div>
      </footer>
    </div>
  );
}
