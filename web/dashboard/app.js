/* Dashboard — tabs: fixed cost, variable cost, live income, monthly income, menu,
   debts, ratings, employees, tasks, documents (Wolt / Glovo / Bolt reports from Gmail).  Georgian / English.
   Open with ?demo=1 to try it with sample data (nothing is saved to the server). */

(() => {
"use strict";

// ====================== settings ======================
const API = "/api/dash";
const DEMO = new URLSearchParams(location.search).get("demo") === "1";
const PAGE = document.body.dataset.page === "main" ? "main" : "dashboard"; // "/" shows the Main overview
const SUBITEMS_ENABLED = false;          // (old idea; fixed costs now have providers instead, see fxProviders)
const LIVE_REFRESH_MS = 2 * 60 * 1000;   // live income auto-refresh
const CURRENCY = "₾";

const TABS = ["fixed", "variable", "live", "monthly", "menu", "debts", "ratings", "employees", "tasks", "documents"];
const FIXED_PRESETS = ["rent", "utilities", "internet", "salaries", "program", "cleaning", "outsourcing"];
const VAR_TYPES = ["goods", "jars", "packaging", "other"];
const PLATFORMS = ["wolt", "glovo", "bolt", "other"];

// ====================== translations ======================
const T = {
  ka: {
    dashboard: "დეშბორდი", home: "← მთავარი", password: "პაროლი", login: "შესვლა", logout: "გასვლა",
    role_ceo: "დირექტორი", role_manager: "მენეჯერი", role: "ვინ შედის",
    pw_title: "ახალი პაროლი", pw_why: "გაგრძელებამდე აირჩიეთ პირადი პაროლი, მინიმუმ 12 სიმბოლო. ის მხოლოდ თქვენ უნდა იცოდეთ.",
    pw_current: "ამჟამინდელი პაროლი", pw_new: "ახალი პაროლი", pw_again: "გაიმეორეთ ახალი პაროლი",
    pw_wrong: "ამჟამინდელი პაროლი არასწორია", pw_too_short: "პაროლი მინიმუმ 12 სიმბოლო უნდა იყოს", pw_too_long: "პაროლი ძალიან გრძელია",
    pw_same: "ახალი პაროლი ძველისგან უნდა განსხვავდებოდეს", pw_mismatch: "ახალი პაროლები არ ემთხვევა",
    conflict: who => `${who || "სხვა ადამიანმა"} ეს სია ამასობაში შეცვალა. ბოლო ცვლილება არ შენახულა: ჩაიტვირთა ახალი სია, გაიმეორეთ ცვლილება.`,
    wrong_password: "პაროლი არასწორია", too_many: "ძალიან ბევრი მცდელობა — სცადეთ 15 წუთში",
    not_set: "პაროლი ჯერ არ არის დაყენებული — გაგზავნეთ /password ბოტთან", saved: "შენახულია", save_failed: "ვერ შეინახა",
    tab_fixed: "ფიქსირებული ხარჯები", tab_variable: "ცვლადი ხარჯები", tab_live: "შემოსავალი ახლა",
    tab_monthly: "თვიური შემოსავალი", tab_debts: "ვალები", tab_ratings: "რეიტინგები",
    tab_employees: "თანამშრომლები", tab_tasks: "დავალებები", tab_menu: "მენიუ",
    tab_documents: "დოკუმენტები",
    docs_sub: "Wolt-ის, Glovo-ს და Bolt-ის ანგარიშები და ინვოისები Gmail-იდან — ფაილებით.",
    docs_all: "ყველა", docs_all_dates: "ყველა თარიღი", docs_clear_dates: "თარიღის გასუფთავება",
    docs_search: "ძებნა: სათაური, ტექსტი, ფაილი…", docs_connect: "Gmail-ის მიერთება", docs_connect_title: "Gmail ჯერ არ არის მიერთებული",
    docs_connect_steps: "დააჭირეთ ღილაკს და აირჩიეთ ის Gmail, სადაც ანგარიშები მოდის. Google გაჩვენებთ გაფრთხილებას „Google hasn't verified this app“ — დააჭირეთ „Advanced“ → „Go to … (unsafe)“, მონიშნეთ ორივე უფლება (Gmail-ის წაკითხვა და გაგზავნა) და დააჭირეთ „Continue“. ეს ერთხელ ხდება.",
    docs_readonly: "Gmail-ში არაფერს ვცვლით და არ ვშლით; ვაგზავნით მხოლოდ იმას, რასაც „გასაგზავნში“ დაამტკიცებთ.",
    docs_not_configured: "Google-ის გასაღებები (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET) Cloudflare-ში ჯერ არ არის დამატებული.",
    docs_reconnect: "Gmail-თან კავშირი გაწყდა (უფლება გაუქმდა ან პაროლი შეიცვალა) — მიაერთეთ თავიდან.",
    docs_connected_as: "Gmail: {email}", docs_disconnect: "გათიშვა", docs_disconnect_q: "გავთიშო Gmail? შენახული დოკუმენტები და ფაილები დარჩება.",
    docs_refresh: "განახლება", docs_checking: "ვამოწმებ Gmail-ს…", docs_last: "ბოლოს შემოწმდა: {t}",
    docs_pending: " ძველი წერილები იტვირთება — დარჩა {n}", docs_capped: "დღევანდელი ლიმიტი ამოიწურა — დანარჩენი ხვალ ჩაიტვირთება თავისით.",
    docs_err: "Gmail-ის შეცდომა", docs_none: "ამ ფილტრით დოკუმენტი არ მოიძებნა", docs_empty_first: "ჯერ არაფერი ჩატვირთულა — დააჭირეთ „განახლება“.",
    docs_date: "თარიღი", docs_app: "აპი", docs_title: "სათაური", docs_period: "პერიოდი", docs_files: "ფაილები",
    docs_view: "ნახვა", docs_download: "ჩამოტვირთვა", docs_open_gmail: "Gmail-ში გახსნა", docs_email: "წერილი",
    docs_loading_email: "წერილი იტვირთება…", docs_email_gone: "წერილი Gmail-ში აღარ არის — ნაჩვენებია შენახული ტექსტი.",
    docs_email_offline: "Gmail-ს ვერ დავუკავშირდი — ნაჩვენებია შენახული ტექსტი.",
    docs_link_login: "ვერ ჩამოვტვირთე — Bolt შესვლას ითხოვს; გახსენით ბმული.", docs_link_expired: "ბმულს ვადა გაუვიდა.",
    docs_link_failed: "ვერ ჩამოვტვირთე — გახსენით ბმული.", docs_link_later: "ვერ ჩამოვტვირთე — გახსენით ბმული.",
    docs_link_too_big: "ფაილი 10 MB-ზე დიდია — გახსენით Gmail-ში.", docs_preview_more: "ნაჩვენებია პირველი {n} ხაზი",
    gm_ok: "Gmail მიერთებულია — ვტვირთავ ანგარიშებს…", gm_denied: "Gmail-ის მიერთება გაუქმდა.", gm_expired: "მიერთების დრო ამოიწურა — სცადეთ თავიდან.",
    gm_token_failed: "Google-მა შესვლა ვერ დაადასტურა — სცადეთ თავიდან.", gm_no_scope: "Gmail-ის წაკითხვის უფლება არ მონიშნეთ — სცადეთ თავიდან და მონიშნეთ ის.",
    gm_no_refresh: "Google-მა გასაღები არ გასცა — სცადეთ თავიდან.", gm_not_configured: "Google-ის გასაღებები Cloudflare-ში ჯერ არ არის დამატებული.",
    gm_ok_nosend: "Gmail მიერთებულია, მაგრამ გაგზავნის უფლება არ მონიშნეთ — დოკუმენტების გაგზავნისთვის მიაერთეთ თავიდან და მონიშნეთ ორივე უფლება.",
    docs_box_all: "ყველა დოკუმენტი", docs_box_out: "გასაგზავნი",
    docs_sel: "მონიშნული: {n}", docs_dl_sel: "მონიშნულის ჩამოტვირთვა", docs_dl_all: "ყველას ჩამოტვირთვა ({n})",
    docs_to_out: "გასაგზავნში დამატება", docs_approve_sel: "მონიშნულის დამტკიცება ({n})", docs_approve_all: "ყველას დამტკიცება ({n})",
    docs_sel_all: "ყველას მონიშვნა", docs_zip_making: "ZIP მზადდება… {d} / {n}", docs_zip_done: "ჩამოტვირთულია: {n} ფაილი",
    docs_zip_none: "მონიშნულ დოკუმენტებში ფაილი არ არის", docs_zip_missing: "{n} ფაილი ვერ ჩამოვტვირთე", docs_zip_demo: "დემოში ფაილები არ ჩამოიტვირთება",
    docs_links_file: "ბმულები", docs_out_added: "გასაგზავნში დაემატა: {n}", docs_out_none_new: "მონიშნული უკვე გასაგზავნშია ან გაგზავნილია",
    docs_st_sent: "გაგზავნილია {t}", docs_st_wait: "ელოდება დამტკიცებას", docs_st_err: "ვერ გაიგზავნა: {e}",
    docs_to: "მიმღებები", docs_to_add: "დამატება", docs_to_new: "ახალი მისამართი…", docs_to_remove: "წაშლა",
    docs_to_bad: "მისამართი არასწორია", docs_to_last: "ერთი მიმღები მაინც უნდა დარჩეს", docs_to_many: "მაქსიმუმ 10 მიმღები",
    docs_auto: "ავტომატური გაგზავნა", docs_auto_hint: "ჩართვისას ახალი ანგარიშები დამტკიცების გარეშე გაიგზავნება (საათში ერთხელ).",
    docs_auto_on_q: "ჩავრთო ავტომატური გაგზავნა? ყველა მოლოდინში მყოფი და ახალი ანგარიში დამტკიცების გარეშე გაიგზავნება მისამართებზე: {to}",
    docs_auto_on: "ავტომატური გაგზავნა ჩართულია", docs_auto_off: "ავტომატური გაგზავნა გამორთულია",
    docs_out_since: "აქ ხვდება {d}-დან მოსული ყველა ანგარიში. ძველის დამატება: „ყველა დოკუმენტი“ → მონიშნეთ → „გასაგზავნში დამატება“.",
    docs_need_send: "გაგზავნისთვის Gmail-ს გაგზავნის უფლება სჭირდება: დააჭირეთ „თავიდან მიერთება“ და Google-ის გვერდზე მონიშნეთ ორივე უფლება (წაკითხვა და გაგზავნა).",
    docs_reconnect_btn: "თავიდან მიერთება", docs_out_empty: "დასამტკიცებელი არაფერია",
    docs_send_q: "გავაგზავნო {n} დოკუმენტი მისამართებზე: {to}?", docs_sending: "იგზავნება… {d} / {n}",
    docs_sent_ok: "გაიგზავნა: {n}", docs_sent_fail: "ვერ გაიგზავნა: {n}",
    docs_err_too_big: "ფაილები 24 MB-ზე მეტია (Gmail-ის ლიმიტი)", docs_err_no_send: "გაგზავნის უფლება არ არის",
    menu_sub: "Syrve-დან: რა და რამდენი გაიყიდა, ფასი, რეცეპტის თვითღირებულება და მარჟა (დღგ-ს გარეშე). დააჭირეთ კერძს — გამოჩნდება რეცეპტი.",
    dish: "კერძი", sold: "გაიყიდა", revenue: "ნავაჭრი", price: "ფასი", cost_short: "თვითღირ.", margin: "მარჟა", food_cost_pct: "Food cost", now: "ახლა",
    delivery: "მიტანა", delivery_hint: "მიტანის ფასი Syrve-ის Wolt / Glovo / Bolt გაყიდვებიდან (აქციის გარეშე — სამივეზე ერთია). ▸ — თითო აპლიკაცია: აქცია და მარჟა მიმდინარე ფასით.",
    commission: "საკომისიო", comm_hint: "აპლიკაციის საკომისიო % — ერთხელ ჩაწერეთ (კონტრაქტიდან), მარჟა და Food cost მიტანაზე მის შემდეგ ითვლება.",
    comm_missing: "საკომისიო არ არის შეყვანილი — მარჟა სრულ ფასზეა", promo: "აქცია", last_sold: "ბოლოს გაიყიდა", sold_period: "პერიოდში გაიყიდა",
    not_sold_90: "90 დღეში არ გაყიდულა", after_comm: "საკომისიოს შემდეგ", delivery_err: "მიტანის ფასები ვერ წავიკითხე",
    items_sold: "გაყიდული ერთეული", avg_margin: "საშუალო მარჟა", best_seller: "ყველაზე გაყიდვადი",
    monthly_chart: "თვეების დიაგრამა", by_month: "თვეების მიხედვით",
    monthly_margin_note: "თვის მარჟა: Syrve-ის მიერ გაყიდვის დროს ჩაწერილი თვითღირებულებით, დღგ-ს გარეშე.",
    avg_items_sold: "საშუალო გაყიდული ერთეული", avg_per_day: "დღეში · {n} დღე გაყიდვებით",
    all_groups: "ყველა ჯგუფი", only_sold: "მხოლოდ გაყიდული", sort_sold: "გაყიდვადობით", sort_revenue: "ნავაჭრით", sort_margin: "მარჟით",
    no_recipe: "რეცეპტი არ არის", recipe_tree: "რეცეპტი (ხე)", recipe_flat: "ნედლეული (ჯამი)", ingredient: "ინგრედიენტი", raw: "ნედლეული",
    qty: "რაოდენობა", unit_price: "ფასი / ერთ.", value: "ღირებულება", share: "წილი", semi: "ნახევარფაბრიკატი", total_cost: "სულ თვითღირებულება",
    price_vat: "ფასი (დღგ-ით)", margin_novat: "მარჟა (დღგ-ს გარეშე)", one_unit: "ერთი ერთეული", rank: "რეიტინგი", sold_when: "როდის გაიყიდა",
    missing_price: "⚠ Syrve-მ ზოგი ინგრედიენტის თვითღირებულება არ დააბრუნა — ეს სტრიქონები „—“-ით არის აღნიშნული.",
    prices_loading: "Syrve-დან თვითღირებულებები იტვირთება… დარჩა {n} კერძი. გვერდი თავისით განახლდება.",
    estimated_note: "* — მარაგში არ არის, ამიტომ ფასი შეფასებულია (ბოლო შესყიდვის ფასით ან ნახევარფაბრიკატის რეცეპტით), როგორც Syrve-ის რეცეპტში.",
    stock_priced: "მარაგის ფასით", food_cost_vat: "Food cost (ფასიდან დღგ-ით)",
    flat_differs: "ნედლეულის ჯამი {a} — განსხვავდება რეცეპტის თვითღირებულებისგან ({b}), რადგან Syrve ნახევარფაბრიკატს საკუთარი თვითღირებულებით ითვლის და არა მისი ინგრედიენტების ჯამით.",
    invoice_err: "მომწოდებლების ზედნადებებიდან ფასები ვერ წამოვიდა",
    recipes_err: "Syrve-დან რეცეპტები ვერ წამოვიდა", cost_err: "ინგრედიენტების ფასები ვერ წამოვიდა", no_dishes: "კერძები არ მოიძებნა",
    flat_note: "ყველაფერი დაყვანილია ნედლეულამდე და შეჯამებულია. ყველაზე ძვირი ინგრედიენტი ზემოთაა.", tm_mode: "სატესტო რეჟიმი", tm_off: "ტესტის გამორთვა", tm_tag: "ტესტი", tm_note: "სატესტო რეჟიმი: შეცვალეთ რაოდენობა, ფასი ან ინგრედიენტები და ნახეთ, რა მოხდება. Syrve-ში არაფერი იგზავნება და არსად ინახება — ღილაკის ხელახლა დაჭერით ყველაფერი ქრება.", tm_tree_note: "ნახევარფაბრიკატის რაოდენობის შეცვლა მის ინგრედიენტებსაც პროპორციულად ცვლის. ✕ — ამოღება, ↺ — დაბრუნება.", tm_was: "იყო", tm_same: "უცვლელი", tm_pp: "პ.პ.", tm_added: "დამატებული", tm_remove: "ამოღება", tm_restore: "დაბრუნება", tm_search: "+ ინგრედიენტის დამატება: მოძებნეთ Syrve-ში", tm_none: "ვერაფერი მოიძებნა", tm_noprice: "ფასი?", tm_dlprice: "ფასი აპში",
    nd_new: "ახალი კერძი", nd_edit: "ახალი კერძი — რედაქტირება", nd_tag: "ახალი", nd_s_name: "სახელი", nd_s_group: "კატეგორია", nd_s_items: "ინგრედიენტები", nd_s_price: "ფასი", nd_name: "კერძის სახელი", nd_name_req: "ჩაწერეთ სახელი", nd_name_dup: "ამ სახელით კერძი Syrve-ში უკვე არის", nd_group_req: "აირჩიეთ კატეგორია", nd_next: "შემდეგი", nd_back: "უკან", nd_to_price: "ფასზე გადასვლა", nd_add: "ინგრედიენტის დამატება", nd_items_empty: "ჯერ ინგრედიენტი არ არის", nd_items_req: "დაამატეთ მინიმუმ ერთი ინგრედიენტი", nd_qty_req: "ჩაწერეთ რაოდენობა", nd_price_req: "ჩაწერეთ ფასი: {name}", nd_save_item: "შენახვა", nd_cancel: "გაუქმება", nd_search: "მოძებნეთ პროდუქტი Syrve-ის ბაზაში", nd_min: "მინიმალური ფასი (მოგება 0)", nd_suggest: "რეკომენდებული (მარჟა {m}%)", nd_use: "ამ ფასის აღება", nd_loss: "ამ ფასზე კერძი ზარალშია", nd_price_bad: "ჩაწერეთ ფასი", nd_save: "კერძის შენახვა", nd_delete: "კერძის წაშლა", nd_close: "დახურვა", nd_note: "ინახება მხოლოდ დეშბორდში — Syrve-ში არაფერი იგზავნება, ნამდვილი კერძი Syrve-ში ხელით უნდა დაემატოს. ინგრედიენტის ფასი დამატების დღისაა.", nd_dl_hint: "ცარიელი = ფასი + 4 ₾", nd_one: "1 ერთეულზე",
    rc_one: "Word-ში ჩამოტვირთვა", rc_sel: "მონიშნულის ჩამოტვირთვა", rc_all: "ყველას ჩამოტვირთვა", rc_tick_first: "ჯერ მონიშნეთ კერძები", rc_tick: "მონიშვნა", rc_tick_all: "ყველას მონიშვნა", rc_title: "რეცეპტები Word-ში", rc_n: "{n} რეცეპტი", rc_download: "Word-ის ჩამოტვირთვა", rc_note: "სათაური და ინგრედიენტის სახელი შეგიძლიათ შეცვალოთ. ინგრედიენტის ახალი სახელი ყველა ბარათზე გამოჩნდება და დაიმახსოვრება; ცარიელი ველი = სახელი Syrve-დან. შეფუთვა ფაილში არ ჩაიწერება.", rc_skipped: "რეცეპტი არ აქვს — ფაილში არ ჩაიწერება", rc_done: "ჩამოტვირთულია: {n} რეცეპტი", rc_none: "არცერთ ამ კერძს რეცეპტი არ აქვს", rc_file: "რეცეპტები",
    semi_open_all: "ყველას გახსნა", semi_close_all: "ყველას დახურვა", tree_note: "▸ / ▾ — ნახევარფაბრიკატის გახსნა / დახურვა. ფასები: Syrve-ს თვითღირებულება.",
    rent: "ქირა", utilities: "კომუნალური", internet: "ინტერნეტი", salaries: "ხელფასები",
    program: "პროგრამის მომსახურება", cleaning: "დასუფთავება", outsourcing: "აუთსორსინგი",
    category: "კატეგორია", amount: "თანხა", due_day: "გადახდის დღე", status: "სტატუსი", comment: "კომენტარი",
    paid: "გადახდილი", unpaid: "გადაუხდელი", total: "ჯამი", per_month: "თვეში",
    paid_this_month: "გადახდილი ამ თვეში", left_to_pay: "დარჩენილი გადასახდელი", next_due: "შემდეგი გადახდა",
    add_category: "კატეგორიის დამატება", add: "დამატება", export: "ექსპორტი Excel-ში", name: "დასახელება",
    delete: "წაშლა", confirm_delete: "წავშალო?", none: "—", day: "რიცხვი",
    fixed_sub: "ერთი სია ყველა თვისთვის. „გადახდილი“ ყოველი თვის დასაწყისში თავიდან იწყება. თუ ხაზს თანამშრომელი აქვს მიბმული, მისი ხელფასი ბანკიდან მოდის; ვინც ბანკით არ იღებს, დაამატეთ იმავე ხაზში სახელით.",
    fx_bank: "ბანკიდან", fx_typed: "ხელით", fx_old: "სახელი არ აქვს — არ ითვლება", fx_need_name: "ჩაწერეთ სახელი, რომ ჩაითვალოს", fx_in_bank: "უკვე ითვლება ბანკიდან", fx_no_salary: "ამ თვეში ბანკში ხელფასი არ ჩანს — ითვლება ხელით ჩაწერილი თანხა", fx_approx: "დაახლოებით",
    sal_failed: "ბანკის ხელფასები ვერ ჩაიტვირთა — ითვლება ხელით ჩაწერილი თანხები",
    fx_provider: "დასახელება", fx_providers_n: "{n} მიმწოდებელი", fx_add_provider: "+ მიმწოდებელი", fx_name_ph: "პირი / კომპანია",
    fx_account: "ანგარიშის ნომერი", fx_iban: "ანგარიშის ნომერი (IBAN)", fx_pid: "ს/კ ან პირადი ნომერი", fx_acc_n: "{k}/{n} ანგარიში",
    fx_files: "ფაილები", fx_upload: "+ PDF", fx_rename: "სახელის შეცვლა", fx_uploading: "იტვირთება…",
    fx_only_pdf: "მხოლოდ PDF ფაილი", fx_too_big: "ფაილი 10 MB-ზე დიდია", fx_partly: "{k}/{n} გადახდილი",
    every_month_on: "ყოველი თვის", overdue: "ვადაგადაცილებული",
    goods: "საქონელი", jars: "ქილები", packaging: "შეფუთვა", other: "სხვა", type: "ტიპი", date: "თარიღი",
    month: "თვე", var_sub: "საქონლის ღირებულება და დამატებითი ხარჯები (ქილები, შეფუთვა).",
    no_entries: "ჩანაწერები ჯერ არ არის", month_total: "თვის ჯამი",
    today_income: "დღევანდელი შემოსავალი", orders: "შეკვეთები", avg_check: "საშუალო ჩეკი",
    by_payment: "გადახდის ტიპის მიხედვით", by_hour: "საათების მიხედვით", refresh: "განახლება",
    updated: "განახლდა", live_sub: "მონაცემები Syrve-დან, ახლდება ყოველ 2 წუთში.",
    range_sub: "მონაცემები Syrve-დან არჩეული პერიოდისთვის.", income_range: "შემოსავალი", by_day: "დღეების მიხედვით",
    by_hour_avg: "საათების მიხედვით · საშუალო დღეში", days_with_sales: "{n} დღე გაყიდვებით",
    avg_by_day: "საშუალო ჩეკი · დღეების მიხედვით", avg_by_hour: "საშუალო ჩეკი · საათების მიხედვით",
    avg_all_days: "ყველა დღე ერთად", avg_no_marketing: "მარკეტინგის გარეშე", orders_n: "{n} შეკვეთა",
    by_weekday: "საშუალოდ კვირის დღის მიხედვით", wd_sub: "დღეები გაყიდვებით · დღევანდელი დაუმთავრებელი დღე არ ითვლება",
    wd_tip: "{d}: {v} · {n} დღე · საშ. {o} შეკვეთა · საშ. ჩეკი {c}", wd_none: "{d}: ამ პერიოდში გაყიდვების დღე არ არის",
    wdays_full: ["ორშაბათი", "სამშაბათი", "ოთხშაბათი", "ხუთშაბათი", "პარასკევი", "შაბათი", "კვირა"],
    peak1: "1-ლი პიკი", peak2: "მე-2 პიკი", lowest: "ყველაზე დაბალი",
    pick_today: "დღეს", pick_yesterday: "გუშინ", pick_week: "ეს კვირა", pick_month: "ეს თვე", pick_last_month: "წინა თვე", pick_6m: "6 თვე", pick_12m: "12 თვე",
    pick_end: "აირჩიეთ ბოლო დღე", wdays: ["ორშ", "სამ", "ოთხ", "ხუთ", "პარ", "შაბ", "კვ"],
    pay_click: "დააჭირეთ ტიპს — ნახავთ ყველა გადახდას", order_no: "შეკვ. №", customer: "კლიენტი", cashier: "მოლარე",
    products: "პროდუქტები", waybill: "ზედნადები (rs.ge)", by_customer: "კლიენტების მიხედვით", close: "დახურვა",
    wb_found: "ზედნადები", wb_missing: "rs.ge-ზე ვერ მოიძებნა", wb_diff: "თანხა განსხვავდება", wb_none: "ზედნადები",
    wb_of: "{a} / {b} ზედნადებით", no_orders: "გადახდები არ არის", not_income: "შემოსავალში არ ითვლება · მენიუს ფასით",
    at_menu_price: "მენიუს ფასით", wo_note: "ჩამოწერის აქტი · თვითღირებულებით · {n} აქტი",
    split_line: "გაყიდვები {a} · მარკეტინგი {b} · ჩამოწერა {c}", wo_error: "ჩამოწერის აქტები Syrve-დან ვერ წავიკითხე",
    wo_acts: "აქტი", act_no: "აქტი №", store: "საწყობი", comment: "კომენტარი", no_acts: "ამ პერიოდში აქტი არ არის", items_col: "პროდუქტები",
    wb_uploaded: "ატვირთულია", wb_not_uploaded: "არ არის ატვირთული", time: "დრო", more_items: "კიდევ {n}",
    cash: "ნაღდი", card: "ბარათი", credit: "კრედიტი",
    income: "შემოსავალი", fixed: "ფიქსირებული", variable: "ცვლადი", profit: "მოგება",
    this_month: "ეს თვე", last_month: "წინა თვე", profit_this_month: "მოგება ამ თვეში",
    monthly_sub: "შემოსავალი Syrve-დან. მოგება = შემოსავალი − საკვები − ჩამოწერები − ფიქსირებული − ცვლადი − აპების ხარჯი. დააჭირეთ თვეს, რომ ნახოთ ჩამოწერები, Wolt, Glovo და Bolt.",
    writeoffs: "ჩამოწერები", wo_spoiled: "გაფუჭებული პროდუქცია", wo_expired: "ვადაგასული პროდუქცია", wo_marketing: "მარკეტინგი", wo_load_failed: "ჩამოწერები Syrve-დან ვერ ჩაიტვირთა — მოგებას არ აკლდება",
    vat_sales: "დღგ გაყიდვებზე", vat_inside: "შემოსავლის შიგნითაა", vat_word: "დღგ", vat_after_short: "დღგ-ს შემდეგ", vat_after: "მოგება დღგ-ს შემდეგ",
    vat_note: "დღგ გაყიდვებზე = შემოსავალი − შემოსავალი ÷ 1.18. შესყიდვებზე გადახდილი დღგ აქ არ აკლდება, ამიტომ ეს არ არის გადასახდელი დღგ და რეალური შედეგი შეიძლება უკეთესი იყოს. ზუსტ თანხას ბუღალტერი ითვლის.",
    apps_cost: "აპების ხარჯი", ap_title: "მიტანის სერვისები", ap_approx: "დაახლოებით", ap_total: "სულ",
    ap_sales: "გაყიდვები Syrve-ში", ap_deducted: "აპებმა დააკავეს", ap_left: "დაგვრჩა", ap_of_sales: "გაყიდვების {p}%", ap_head_inv: "ინვოისების მიხედვით",
    ap_gross: "გაყიდვები სრული ფასით", ap_promo: "ჩვენი ფასდაკლებები", ap_net: "გაყიდვები ფასდაკლების შემდეგ",
    ap_k_takeaway: "წაღების საკომისიო (takeaway)", ap_k_delivery: "მიტანის საკომისიო (delivery)", ap_k_plus: "Wolt+ / Prime / Bolt Plus", ap_k_commission: "საკომისიო",
    ap_k_adds: "დამატებების საკომისიო", ap_k_ads: "რეკლამა და მარკეტინგი", ap_k_campfee: "კამპანიის გადასახადი", ap_k_credits: "კრედიტები მომხმარებლებისთვის",
    ap_k_refund: "დაბრუნებები და კორექტირებები", ap_k_platform: "პლატფორმის საფასური", ap_k_share: "აპის წილი კამპანიებში (გვიბრუნებს)", ap_k_other: "სხვა",
    ap_adds: "მოგვიანებით დამატებული პროდუქტები", ap_billed: "დაკავებულია ინვოისებით", ap_vat: "აქედან დღგ", ap_est: "დღეები ინვოისის გარეშე ({p}%)", ap_est_days: "{d} დღე, გაყიდვები {s}",
    ap_cost: "სულ დაკავებული", ap_pct: "გაყიდვების პროცენტი", ap_payout: "ჩასარიცხი ინვოისებით", ap_cash: "ნაღდით უკვე მიღებული",
    ap_none: "ამ თვეზე აპების ინვოისები არ გვაქვს — სრულად ისინი იწყება თვიდან: {m}. აპების ხარჯი ამ თვის მოგებას არ აკლდება.",
    ap_invoices: "ინვოისების შემოწმება", ap_inv_hint: "მწვანე: Syrve, ინვოისი და ბანკი ერთმანეთს ემთხვევა (1 ₾-მდე სხვაობა ითვლება დამთხვევად).",
    ap_app: "აპი", ap_period: "პერიოდი", ap_c_inv: "ინვოისში", ap_c_syrve: "Syrve-ში", ap_c_ded: "დაკავებული", ap_c_pay: "ჩასარიცხი", ap_c_bank: "ბანკში", ap_c_state: "შედეგი",
    ap_s_good: "ემთხვევა", ap_s_wait: "ველოდებით თანხას", ap_s_reading: "ბანკი ჯერ იკითხება", ap_s_diff: "სხვაობა {d}", ap_s_late: "თანხა არ ჩანს ბანკში", ap_s_nobank: "გაყიდვები ემთხვევა, ბანკი ვერ შემოწმდა",
    ap_s_nosyrve: "Syrve-ს მონაცემი არ არის", ap_corr: "კორექტირება", ap_nothing_due: "ჩასარიცხი არ არის", ap_more_inv: "ინვოისში მეტია", ap_more_syrve: "Syrve-ში მეტია", ap_with: "{n} ინვოისი ერთად",
    ap_orders: "შეკვეთების ნახვა", ap_orders_hide: "დამალვა", ap_only_inv: "ინვოისშია, Syrve-ში არ არის", ap_only_syrve: "Syrve-შია, ინვოისში არ არის", ap_changed: "თანხა განსხვავდება",
    ap_orders_same: "ყველა შეკვეთა ემთხვევა — სხვაობა თავად ინვოისის ჯამშია.", ap_orders_note: "შეკვეთები შედარებულია დღით, დროითა და თანხით, ამიტომ მსგავსი შეკვეთები შეიძლება იშვიათად აირიოს.", ap_orders_nofile: "ამ ინვოისს შეკვეთების სია არ ახლავს.",
    ap_outside: "გაყიდვები Syrve-ში არ არის — მოგებას არ აკლდება", ap_outside_note: "ამ თვეში აპების გაყიდვები Syrve-ში (და შემოსავალში) არ ჩანს ან ნაწილობრივ ჩანს — ინტეგრაცია ივლისის დასაწყისში ჩაირთო. ამიტომ მათი დაკავებული თანხა მოგებას არ აკლდება და მხოლოდ საინფორმაციოდ არის ნაჩვენები.", ap_s_part: "თანხა მოვიდა; Syrve-ში ეს გაყიდვები არ არის",
    ap_reading: "ინვოისები იკითხება: {d} / {n}", ap_failed: "ვერ წავიკითხე ინვოისები: {n} — მათი დღეები დაახლოებით არის დათვლილი.", ap_load_failed: "აპების ხარჯი ვერ ჩაიტვირთა — მოგებას არ აკლდება",
    ap_bank_reading: "ბანკის ჩარიცხვები ჯერ იკითხება (წაკითხულია {d}-მდე).", ap_bank_unseen: "{a}: ამ აპის ჩარიცხვა დაკავშირებულ ანგარიშებზე არ ჩანს.", ap_wolt_share: "Wolt-ის წილი საერთო კამპანიებში მის ინვოისებში არ წერია, ამიტომ ვერ ჩანს; Bolt-ის წილი ჩანს.",
    monthly_note: "მოგება = შემოსავალი − საკვების თვითღირებულება (Syrve) − ჩამოწერები (გაფუჭებული, ვადაგასული და მარკეტინგი, თვითღირებულებით) − ფიქსირებული − ცვლადი ხარჯები − აპების ხარჯი (რასაც Wolt, Glovo და Bolt ინვოისებით გვაკავებს). თუ დღეს ინვოისი ჯერ არ აქვს, ითვლება ამ აპის საშუალო პროცენტით და ნიშნია „დაახლოებით“. ჩვენი ფასდაკლებები მეორედ არ აკლდება — Syrve-ს გაყიდვები უკვე ფასდაკლების შემდეგაა. ცვლადი ხარჯების „საქონელი“ აქ აღარ აკლდება — ის უკვე თვითღირებულებაშია. ფიქსირებული ხარჯი ყველა თვისთვის მიმდინარე სიიდან ითვლება. ხაზები, რომლებსაც თანამშრომელი აქვს მიბმული, იმ თვის ბანკის ხელფასით ითვლება; მიმდინარე თვე — დაახლოებით, გასული თვის მიხედვით.",
    food_cost: "საკვების თვითღირებულება",
    cost_fallback: "Syrve-ს თვითღირებულება მიუწვდომელია — ნაცვლად ცვლადი ხარჯების „საქონელი“ აკლდება.",
    income_by_month: "შემოსავალი თვეების მიხედვით",
    total_owed: "სულ გადასახდელი", suppliers: "მომწოდებლები", supplier: "მომწოდებელი", owed: "გადასახდელი",
    debts_sub: "rs.ge-ს ზედნადებები − დაბრუნებები − BOG / TBC გადარიცხვები. გადარიცხვა მომწოდებელს საიდენტიფიკაციო კოდით უკავშირდება; კოდის გარეშე გადარიცხვა — ზუსტი სახელით, მსგავსი სახელით კი მხოლოდ თქვენი დადასტურებით. ბანკის საკომისიოები არ ითვლება.", search: "ძებნა",
    no_debts: "ვალები არ არის",
    platform: "პლატფორმა", rating: "რეიტინგი", reviews: "შეფასებები", latest: "ბოლო",
    ratings_sub: "მიტანის აპლიკაციების რეიტინგები. შეიყვანეთ ციფრები აპლიკაციიდან.", history: "ისტორია",
    wolt: "Wolt", glovo: "Glovo", bolt: "Bolt Food", no_rating: "ჯერ არ არის", vs_prev: "წინასთან შედარებით",
    working_today: "დღეს მუშაობს", calendar: "კალენდარი", shift: "ცვლა", on_shift: "ცვლაზეა",
    finished: "დაასრულა", not_arrived: "ჯერ არ მოსულა", nobody_today: "დღეს ცვლები არ არის",
    employees_sub: "ხელფასები — ბანკიდან („ხელფასი“ დანიშნულებაში). როლი, თარიღები, გრაფიკი და ზეგანაკვეთური — ხელით.",
    sal_found: "ბანკიდან ნაპოვნი", sal_found_sub: "ამ ადამიანებს ჩაერიცხათ „ხელფასი“, მაგრამ სიაში არ არიან.", sal_add: "დამატება", sal_ignore: "უგულებელყოფა", sal_restore: "დაბრუნება",
    sal_ignored: "უგულებელყოფილი", sal_last: "ბოლო ხელფასი", sal_count: "გადარიცხვა", sal_sum: "სულ", sal_line: "ფიქს. ხარჯის ხაზი", sal_no_line: "— არჩეული არ არის —",
    sal_paid: "ბანკიდან", sal_none: "ამ თვეში ხელფასი არ ჩარიცხულა.", sal_other_months: "სხვა თვეები", sal_bank: "ბანკი", sal_purpose: "დანიშნულება", sal_added: "დაემატა — აირჩიეთ როლი და ხარჯის ხაზი", sal_added_off: "დაემატა გათიშულად — ბოლო ხელფასი 2 თვეზე ძველია", prev: "‹", next: "›",
    employee: "თანამშრომელი", role: "როლი", pay_type: "ანაზღაურება", pay_hour: "საათობრივი", pay_shift: "ცვლაზე", pay_month: "თვიური",
    rate: "განაკვეთი", pid: "პირადი ნომერი", iban: "ანგარიში (IBAN)", count_from: "ითვლება", active: "აქტიური", inactive: "გათიშული",
    emp_list: "თანამშრომლები", add_emp: "+ თანამშრომელი", emp_deactivated: "ცვლები აქვს — გაითიშა, ისტორია რჩება",
    emp_hint: "ანაზღაურება: საათობრივი = საათები × განაკვეთი, ცვლაზე = სამუშაო დღეები × განაკვეთი, თვიური = სრული თანხა ყოველ თვეს. „ითვლება“ — თარიღი, საიდანაც ითვლება ხელფასი და გადარიცხვები (ცარიელი = ყველა). პირადი ნომრით ან ანგარიშით ბანკის გადარიცხვები ავტომატურად უკავშირდება. „ფიქს. ხარჯის ხაზი“: ხელფასი ამ ხაზში ბანკიდან ჩაითვლება. ვინც ბანკით არ იღებს, ჩაწერეთ იმავე ხაზში ფიქსირებულ ხარჯებში, სახელით.",
    day_shifts: "ცვლები", add_shift: "+ ცვლა", from_t: "დან", to_t: "მდე", hours: "საათი", overtime: "ზეგანაკვეთური", note: "შენიშვნა",
    month_summary: "თვის ჯამი", shifts_n: "ცვლა", days_n: "დღე", click_day: "დააჭირეთ დღეს ცვლების ჩასაწერად", starts: "იწყება",
    add_emp_first: "ჯერ დაამატეთ თანამშრომელი ქვემოთ, სიაში.", bad_time: "დრო ჩაწერეთ ასე: 09:00",
    days: ["ორშ", "სამ", "ოთხ", "ხუთ", "პარ", "შაბ", "კვი"],
    months: ["იანვარი", "თებერვალი", "მარტი", "აპრილი", "მაისი", "ივნისი", "ივლისი", "აგვისტო", "სექტემბერი", "ოქტომბერი", "ნოემბერი", "დეკემბერი"],
    daily_tasks: "ყოველდღიური დავალებები", overall_tasks: "ზოგადი დავალებები", task: "დავალება",
    assignee: "პასუხისმგებელი", due: "ვადა", done_today: "შესრულებულია დღეს", tasks_sub: "ყოველდღიური სია ყოველ დღე თავიდან იწყება.",
    needs_check: "შესამოწმებელი", open_tasks: "ღია დავალებები", done: "შესრულებული", no_tasks: "დავალებები ჯერ არ არის",
    syrve_error: "Syrve-დან მონაცემები ვერ მივიღე", loading: "იტვირთება…",
    demo: "დემო რეჟიმი — ნიმუშის მონაცემები, არაფერი ინახება.",
    main: "მთავარი", app_name: "Focacceria", open: "გახსნა", profit_month: "მოგება ამ თვეში",
    profit_so_far: "მოგება დღემდე", fx_days: "{d} / {n} დღე", expected_profit: "მოსალოდნელი მოგება თვის ბოლოს",
    expected_how: "დაახლოებით: დღემდე გაყიდვების ტემპით, მთელი ფიქსირებული ხარჯით", supplier_debts: "მომწოდებლების ვალი",
    debts_not_in_profit: "მოგებას არ აკლდება: საკვები უკვე ითვლება თვითღირებულებაში",
    fx_by_day_note: "მიმდინარე თვეში ფიქსირებული ხარჯი დღეების მიხედვით ითვლება: მთელი თვის თანხა × გასული დღეები ÷ თვის დღეები. მოსალოდნელი მოგება: შემოსავალი, საკვები, ჩამოწერები და აპების ხარჯი იგივე ტემპით მთელ თვეზე, ცვლადი ხარჯი ჩაწერილის მიხედვით, ფიქსირებული მთლიანად.",
    expenses: "ხარჯები", left_to_pay_all: "სულ გადასასახდელი", debts_short: "ვალები", fixed_short: "ფიქს.",
    variable_short: "ცვლ.", avg_rating: "რეიტინგი", average: "საშუალო", vs_last_month: "წინა თვესთან",
    load_failed: "ვერ ჩაიტვირთა", unpaid_total: "გადაუხდელი", today: "დღეს",
    dv_main_hint: "ეს თანხა ჩანს მთავარ გვერდზე",
    wb_count: "ზედნადები", returns_col: "დაბრუნება",
    cat_other: "სხვა ხარჯი",
    who_q: "ვინ არის ეს?", comment_ph: "კომენტარი (მაგ. ქირა, რემონტი)…",
    rsge_not_connected: "rs.ge არ არის დაკავშირებული: Cloudflare-ში საჭიროა RSGE_SERVICE_USER და RSGE_SERVICE_PASSWORD.",
    rsge_need_start: "ქვემოთ, ბანკის პარამეტრებში მიუთითეთ თარიღი — ზედნადებებიც და გადარიცხვებიც ამ თარიღიდან ითვლება.",
    rsge_loading: "იტვირთება rs.ge-ს ზედნადებები… {a} / {b} თვე", rsge_no_returns: "rs.ge-ზე „უკან დაბრუნების“ ტიპი ვერ ვიპოვე — დაბრუნებები არ აკლდება.",
    paid_bank: "გადახდილი (ბანკი)", tax_id: "ს/კ",
    recipient: "მიმღები",
    last: "ბოლო",
    confirm: "დადასტურება",
    bank: "ბანკი", last_sync: "ბოლო სინქრ.",
    bank_settings: "ბანკის პარამეტრები", history_from: "ისტორია თარიღიდან", bog_accounts: "BOG ანგარიშები (IBAN, თითო ხაზზე)",
    save: "შენახვა", tbc_auto: "TBC-ის GEL ანგარიშები ავტომატურად იკითხება", payments_loaded: "გადახდა",
    ignored: "გამოტოვებული", bank_not_connected: "ბანკი არ არის დაკავშირებული",
    bank_secrets_hint: "Cloudflare-ში დაამატეთ Secret-ები: BOG_CLIENT_ID, BOG_CLIENT_SECRET და/ან TBC_CLIENT_ID, TBC_CLIENT_SECRET.",
    need_start: "ქვემოთ, ბანკის პარამეტრებში მიუთითეთ თარიღი, საიდანაც ითვლება ზედნადებები და გადარიცხვები, და BOG-ის ანგარიშები.",
    history_note: "rs.ge-ს ზედნადებებიც და ბანკის გადარიცხვებიც ამ თარიღიდან ითვლება. გადასახადები, საკუთარ ანგარიშებს შორის გადარიცხვები და საკომისიოები ავტომატურად გამოტოვებულია.",
    loading_history: "იტვირთება ბანკის ისტორია…",
    err_tbc_test_keys: "ეს TBC-ის სატესტო გასაღებებია (developers.tbcbank.ge-დან) — რეალურ ანგარიშებზე არ მუშაობს. საჭიროა გასაღებები TBC ბიზნეს ინტერნეტბანკიდან: API ინტეგრაცია → ახალი ინტეგრაცია → უფლება „ტრანზაქციების ისტორიის და ამონაწერების ნახვა“. Client ID → TBC_CLIENT_ID, Client Secret → TBC_CLIENT_SECRET.",
    err_tbc_unknown_id: "TBC ამ Client ID-ს არ იცნობს (არც სვაპით). შექმენით ახალი ინტეგრაცია TBC ბიზნეს ინტერნეტბანკში (API ინტეგრაცია, SMS დადასტურებით) და ჩასვით ახალი Client ID და Secret Cloudflare-ში.",
    err_tbc_bad_keys: "TBC გასაღებებს არ იღებს. შეამოწმეთ, რომ ინტეგრაცია აქტიურია და SMS-ით დადასტურებულია, დაკავშირებული მომხმარებელი აქტიურია და აქვს „ისტორიის ნახვის“ უფლება. სატესტო გასაღებები (developers.tbcbank.ge-დან) რეალურ ანგარიშებზე არ მუშაობს: საჭიროა გასაღებები TBC ბიზნეს ინტერნეტბანკიდან (API ინტეგრაცია → ახალი ინტეგრაცია).",
    err_tbc_down: "TBC-ის სერვერი ახლა არ პასუხობს — მოგვიანებით თავად სცდის.",
    note_tbc_swapped: "Client ID და Secret Cloudflare-ში ადგილებშია არეული — აპი ავტომატურად ასწორებს, მაგრამ სასურველია გაასწოროთ.",
    dt_debts: "ვალები",
    dt_nowb: "ზედნადების გარეშე",
    dt_problems: "პრობლემები",
    dt_over: "ზედმეტი გადახდა",
    dt_exp: "ხარჯები",
    ex_total: "ხარჯები სულ", ex_total_hint: "ბანკი + ბარათები + სალაროდან ამოღება", ex_cash: "სალარო (Syrve)", ex_fees: "საკომისიოები",
    ex_apart: "ჯამში არ ითვლება", ex_own: "საკუთარ ანგარიშებს შორის", ex_collection: "ინკასაცია", ex_off: "მონიშნული „არ არის ხარჯი“",
    ex_all_banks: "ყველა წყარო", ex_all_types: "ყველა ტიპი", ex_all_cards: "ყველა ბარათი",
    ex_k_transfer: "გადარიცხვა", ex_k_card: "ბარათი", ex_k_fee: "საკომისიო", ex_k_cash: "სალაროდან", ex_k_collection: "ინკასაცია", ex_k_own: "საკუთარი", ex_k_off: "არ არის ხარჯი",
    ex_date: "თარიღი", ex_to: "ვის / რისთვის", ex_type: "ტიპი", ex_source: "წყარო", ex_acc: "ანგარიში / ბარათი",
    ex_mark: "—", ex_mark_id: "ეს გადახდა — არ არის ხარჯი", ex_mark_rk: "მიმღები მთლიანად — არ არის ხარჯი", ex_unmark: "↩ ხარჯად დაბრუნება",
    ex_by_id: "ეს გადახდა", ex_by_rk: "მთელი მიმღები", ex_card_name: "ბარათის სახელი (მაგ. ვისთანაა):", ex_name: "სახელი",
    ex_pending: "Syrve-დან სალაროს ცვლების {n} ჩანაწერი იკითხება…", ex_cash_err: "Syrve-ის სალარო ვერ წავიკითხე",
    ex_none: "ამ პერიოდში ჩანაწერი არ არის", ex_bank_note: "BOG დღევანდელ გადახდებს მეორე დღეს აჩვენებს. ბანკის მონაცემი ვალების ჩანართის სინქრონიზაციით ახლდება.",
    ex_who: "ვინ", ex_shifts: "{n} სალაროს ცვლა", ex_purchase: "ყიდვის დღე", ex_counted: "ითვლება", ex_yes: "კი", ex_no: "არა",
    col_waybills: "ზედნადებები",
    transfers: "გადარიცხვები",
    paid_all: "გადახდილი",
    manual_paid: "ბანკის გარეშე", by_account: "ანგარიშების მიხედვით", acc_unknown: "ანგარიში ჯერ უცნობია (იკითხება ბანკიდან)", show_account: "ანგარიშის ნახვა",
    rs_confirmed: "დადასტ. rs.ge-ზე",
    undo: "გაუქმება",
    debt_ok: "გადარიცხვა არ არის — ვალი დადასტურებულია",
    how_code: "ს/კ-ით", how_name: "ზუსტი სახელით", not_this: "ეს არ არის ამ მომწოდებლის",
    how_dec: "თქვენი გადაწყვეტილებით",
    showing_tx: "ნაჩვენებია {a} / {b} გადარიცხვა",
    st_over: "ზედმეტი",
    st_problem: "პრობლემა",
    st_debt_ok: "ვალი დადასტ.",
    only_these: "მხოლოდ ეს გადარიცხვები",
    nw_open: "გადარიცხვები ზედნადების გარეშე",
    nw_open_hint: "მიმღების ს/კ არცერთ ზედნადებზე არ არის და სახელითაც არცერთ მომწოდებელს არ ჰგავს",
    nw_wait: "ველოდებით ზედნადებს",
    nw_wait_hint: "ზედნადები იქმნება — როცა ამ კოდით rs.ge-ზე გამოჩნდება, გადარიცხვები ავტომატურად ჩაითვლება",
    other_hint: "ზედნადები არ არის — მომწოდებლების ვალს არ ცვლის",
    code_ph: "საიდენტიფიკაციო კოდი",
    pr_name: "სახელი ემთხვევა, ს/კ — არა",
    pr_name_hint: "ითვლება მხოლოდ მას შემდეგ, რაც ვერსიას დაადასტურებთ",
    versions: "ვერსიები",
    no_version: "ვერსია არ არის — კოდი ხელით",
    none_of_these: "არცერთი არ არის",
    pr_none: "გადარიცხვა საერთოდ არ არის",
    pr_none_hint: "მომწოდებლები, რომლებსაც ზედნადებები აქვთ, მაგრამ არცერთი გადარიცხვა",
    looks_like: "ჰგავს:",
    see_above: "იხ. ზემოთ",
    type_manually: "ხელით შეყვანა",
    confirm_debt: "გადარიცხვა არ არის — ვალს ვადასტურებ",
    over_hint: "მომწოდებლები, რომლებსაც ზედნადებებზე მეტი გადაუხადეთ.",
    excess: "ზედმეტი",
    scope_q: "რომელ გადარიცხვებს ეხება „{name}“-ზე?",
    scope_all: "ამ მიმღების ყველა (მომავალიც)",
    scope_once: "მხოლოდ ეს {n} გადარიცხვა",
    code_q: "მომწოდებლის საიდენტიფიკაციო კოდი (როგორც ზედნადებზეა)",
    code_next: "შემდეგი",
    code_unknown: "კოდით {code} ზედნადები ჯერ არ არის. რა ხდება?",
    opt_wait: "ზედნადები იქმნება",
    opt_never: "ზედნადები არ იქნება → სხვა ხარჯი",
    opt_find: "ზედნადები მოიძებნება",
    opt_none: "ზედნადები არ არის → სხვა ხარჯი",
    manual_code: "მიმღების კოდი, თუ ბანკში სხვა კოდით უხდით",
    manual_pay: "გადახდა ბანკის გარეშე (მაგ. ნაღდი)",
    manual_need: "ჩაწერეთ კოდი ან თანხა", tx_n: "გადარიცხვა",
    dt_cards: "ბარათით", how_card: "ბარათით",
    cd_open: "დასადასტურებელი ბარათით გადახდები",
    cd_open_hint: "ითვლება მხოლოდ დადასტურების შემდეგ. შემოთავაზებულია იგივე თანხის ზედნადები (ნებისმიერი თარიღით, უახლოესი პირველი)",
    cd_confirmed: "დადასტურებული",
    cd_confirmed_hint: "დადასტურებული გადახდები ჩანს „ვალები“-ში, მომწოდებლის დეტალებში",
    cd_shop: "მაღაზია", cd_card: "ბარათი", cd_bought: "ყიდვის დღე", cd_payments: "გადახდები",
    cd_shop_n: "ამ მაღაზიაში {n} დაუდასტურებელი გადახდა",
    cd_pick: "— აირჩიეთ მომწოდებელი —", cd_pick_need: "აირჩიეთ მომწოდებელი",
    cd_by_amount: "იგივე თანხის ზედნადები", cd_by_name: "სახელით ჰგავს", cd_all_sellers: "ყველა მომწოდებელი",
    cd_no_wb: "იგივე თანხის ზედნადები ჯერ არ არის",
    cd_days: "{n} დღის სხვაობა", cd_same_day: "იმავე დღეს",
    cd_wb: "ზედნადები", cd_wait_wb: "ზედნადები ჯერ არ არის",
    cd_scope_all: "ამ მაღაზიის ყველა (მომავალიც)", cd_scope_once: "მხოლოდ ეს გადახდა",
    cd_scope_q: "რომელ გადახდებს ეხება „{name}“-ში?",
    how_cardauto: "ბარათით, ავტომატურად",
    cd_incl_hint: "გადახდილში შედის ბარათით გადახდები",
    cd_auto_off: "ავტომატური დამთხვევა გამორთულია",
    one_pick: "ეს გადარიცხვა", one_tx: "მხოლოდ ეს გადარიცხვა",
    one_q: "ვის ეკუთვნის ეს ერთი გადარიცხვა?",
    comment_opt: "კომენტარი (არასავალდებულო)", purpose: "დანიშნულება",
    pr_purpose: "დანიშნულებაში მომწოდებელია",
    pr_purpose_hint: "გადარიცხვა სხვაზეა, მაგრამ დანიშნულებაში მომწოდებლის სახელი წერია (მაგ. „საქვეანგარიშო შპს ძმები“) — ითვლება დადასტურების შემდეგ",
    pr_purpose_none: "{n} გადარიცხვის დანიშნულებაში ეს მომწოდებელია — იხ. ზემოთ",
    cd_other: "სხვა ხარჯი (ბარათით)",
    cd_none_hint: "{n} ბარათით გადახდა შეიძლება ამ მომწოდებლის იყოს — იხ. „ბარათით“",
    wb_open: "პროდუქტების ნახვა", wb_loading: "იკითხება rs.ge-დან…", wb_nf: "rs.ge-ზე ეს ზედნადები ვერ მოიძებნა", wb_err: "პროდუქტები ვერ წავიკითხე", wb_retry: "თავიდან",
    wb_empty: "ზედნადებში პროდუქტები არ არის", wb_product: "პროდუქტი", wb_qty: "რაოდენობა", wb_price: "ფასი", wb_sum: "თანხა", wb_diff: "პროდუქტების ჯამი",
    df_only: "ნაჩვენებია მხოლოდ:", df_all: "ყველას ჩვენება", df_back: "უკან ვალებში", df_also: "კიდევ:", df_empty: "ამ მომწოდებელზე აქ აღარაფერია გადასაწყვეტი", df_go: "მიზეზის ნახვა",
  },
  en: {
    dashboard: "Dashboard", home: "← Home", password: "Password", login: "Log in", logout: "Log out",
    role_ceo: "CEO", role_manager: "Manager", role: "Who is logging in",
    pw_title: "New password", pw_why: "Before you continue, choose your own password of at least 12 characters. Only you should know it.",
    pw_current: "Current password", pw_new: "New password", pw_again: "New password again",
    pw_wrong: "The current password is wrong", pw_too_short: "The password needs at least 12 characters", pw_too_long: "The password is too long",
    pw_same: "The new password must be different from the old one", pw_mismatch: "The new passwords don't match",
    conflict: who => `${who || "Someone else"} changed this list in the meantime. Your last change was not saved: the new list is loaded, please make the change again.`,
    wrong_password: "Wrong password", too_many: "Too many attempts — try again in 15 minutes",
    not_set: "No password set yet — send /password to the bot", saved: "Saved", save_failed: "Could not save",
    tab_fixed: "Fixed costs", tab_variable: "Variable costs", tab_live: "Live income",
    tab_monthly: "Monthly income", tab_debts: "Debts", tab_ratings: "Ratings",
    tab_employees: "Employees", tab_tasks: "Tasks", tab_menu: "Menu",
    tab_documents: "Documents",
    docs_sub: "Wolt, Glovo and Bolt reports and invoices from Gmail — with their files.",
    docs_all: "All", docs_all_dates: "All dates", docs_clear_dates: "Clear dates",
    docs_search: "Search: subject, text, file…", docs_connect: "Connect Gmail", docs_connect_title: "Gmail isn't connected yet",
    docs_connect_steps: "Press the button and choose the Gmail account the reports arrive in. Google shows a warning “Google hasn't verified this app” — click “Advanced” → “Go to … (unsafe)”, tick both permissions (read and send Gmail) and press “Continue”. You do this once.",
    docs_readonly: "Nothing in Gmail is changed or deleted; only what you approve in “To send” is sent.",
    docs_not_configured: "The Google keys (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET) aren't in Cloudflare yet.",
    docs_reconnect: "The Gmail connection broke (access revoked or password changed) — connect it again.",
    docs_connected_as: "Gmail: {email}", docs_disconnect: "Disconnect", docs_disconnect_q: "Disconnect Gmail? Saved documents and files stay.",
    docs_refresh: "Refresh", docs_checking: "Checking Gmail…", docs_last: "Last checked: {t}",
    docs_pending: " Loading older emails — {n} left", docs_capped: "Today's limit is used up — the rest loads by itself tomorrow.",
    docs_err: "Gmail error", docs_none: "No documents match these filters", docs_empty_first: "Nothing loaded yet — press “Refresh”.",
    docs_date: "Date", docs_app: "App", docs_title: "Subject", docs_period: "Period", docs_files: "Files",
    docs_view: "View", docs_download: "Download", docs_open_gmail: "Open in Gmail", docs_email: "Email",
    docs_loading_email: "Loading the email…", docs_email_gone: "The email is no longer in Gmail — showing the saved text.",
    docs_email_offline: "Couldn't reach Gmail — showing the saved text.",
    docs_link_login: "Couldn't download — Bolt asks for a login; open the link.", docs_link_expired: "The link has expired.",
    docs_link_failed: "Couldn't download — open the link.", docs_link_later: "Couldn't download — open the link.",
    docs_link_too_big: "File over 10 MB — open it in Gmail.", docs_preview_more: "Showing the first {n} rows",
    gm_ok: "Gmail connected — loading the reports…", gm_denied: "Connecting Gmail was cancelled.", gm_expired: "The sign-in took too long — try again.",
    gm_token_failed: "Google didn't confirm the sign-in — try again.", gm_no_scope: "The permission to read Gmail wasn't ticked — try again and tick it.",
    gm_no_refresh: "Google didn't issue a key — try again.", gm_not_configured: "The Google keys aren't in Cloudflare yet.",
    gm_ok_nosend: "Gmail connected, but the permission to send wasn't ticked — to send documents, connect again and tick both permissions.",
    docs_box_all: "All documents", docs_box_out: "To send",
    docs_sel: "Ticked: {n}", docs_dl_sel: "Download ticked", docs_dl_all: "Download all ({n})",
    docs_to_out: "Add to “To send”", docs_approve_sel: "Approve ticked ({n})", docs_approve_all: "Approve all ({n})",
    docs_sel_all: "Tick all", docs_zip_making: "Making the ZIP… {d} / {n}", docs_zip_done: "Downloaded: {n} files",
    docs_zip_none: "The ticked documents have no files", docs_zip_missing: "{n} files couldn't be downloaded", docs_zip_demo: "Files don't download in the demo",
    docs_links_file: "links", docs_out_added: "Added to “To send”: {n}", docs_out_none_new: "The ticked ones are already waiting or sent",
    docs_st_sent: "Sent {t}", docs_st_wait: "Waiting for approval", docs_st_err: "Not sent: {e}",
    docs_to: "Recipients", docs_to_add: "Add", docs_to_new: "New address…", docs_to_remove: "Remove",
    docs_to_bad: "That address isn't valid", docs_to_last: "At least one recipient must stay", docs_to_many: "At most 10 recipients",
    docs_auto: "Automatic sending", docs_auto_hint: "When on, new reports are sent without approval (once an hour).",
    docs_auto_on_q: "Turn on automatic sending? Every waiting and every new report will be sent without approval to: {to}",
    docs_auto_on: "Automatic sending is on", docs_auto_off: "Automatic sending is off",
    docs_out_since: "Every report that arrived from {d} on lands here. To add older ones: “All documents” → tick them → “Add to ‘To send’”.",
    docs_need_send: "Sending needs Gmail's send permission: press “Connect again” and on Google's page tick both permissions (read and send).",
    docs_reconnect_btn: "Connect again", docs_out_empty: "Nothing to approve",
    docs_send_q: "Send {n} documents to: {to}?", docs_sending: "Sending… {d} / {n}",
    docs_sent_ok: "Sent: {n}", docs_sent_fail: "Not sent: {n}",
    docs_err_too_big: "files over 24 MB (Gmail's limit)", docs_err_no_send: "no permission to send",
    menu_sub: "From Syrve: what sold and how much, price, recipe cost and margin (without VAT). Click a dish to see its recipe.",
    dish: "Dish", sold: "Sold", revenue: "Revenue", price: "Price", cost_short: "Cost", margin: "Margin", food_cost_pct: "Food cost", now: "now",
    delivery: "Delivery", delivery_hint: "Delivery price from Syrve's Wolt / Glovo / Bolt sales (without promos — the same on all three). ▸ — each app: its promo and margin at the current price.",
    commission: "Commission", comm_hint: "The app's commission % — type it once (from the contract); delivery margin and food cost count after it.",
    comm_missing: "No commission entered — margin on the full price", promo: "promo", last_sold: "last sold", sold_period: "sold in the period",
    not_sold_90: "not sold in 90 days", after_comm: "after commission", delivery_err: "Could not read delivery prices",
    items_sold: "Items sold", avg_margin: "Average margin", best_seller: "Best seller",
    monthly_chart: "Monthly chart", by_month: "By month",
    monthly_margin_note: "Margin per month uses the cost Syrve booked at the time of sale, excluding VAT.",
    avg_items_sold: "Average items sold", avg_per_day: "per day · {n} days with sales",
    all_groups: "All groups", only_sold: "Only sold", sort_sold: "By sales", sort_revenue: "By revenue", sort_margin: "By margin",
    no_recipe: "no recipe", recipe_tree: "Recipe (tree)", recipe_flat: "Raw ingredients (total)", ingredient: "Ingredient", raw: "Raw ingredient",
    qty: "Quantity", unit_price: "Price / unit", value: "Cost", share: "Share", semi: "semi-finished", total_cost: "Total cost",
    price_vat: "Price (incl. VAT)", margin_novat: "Margin (excl. VAT)", one_unit: "one unit", rank: "rank", sold_when: "When it sold",
    missing_price: "⚠ Syrve returned no cost price for some ingredients — those lines show “—”.",
    prices_loading: "Loading cost prices from Syrve… {n} dishes left. The page will update by itself.",
    estimated_note: "* — not in stock, so the price is estimated (last purchase price, or the semi-finished product's recipe), as on Syrve's recipe card.",
    stock_priced: "priced from stock", food_cost_vat: "Food cost (of price with VAT)",
    flat_differs: "Raw ingredients add up to {a} — different from the recipe cost ({b}) because Syrve prices a semi-finished product at its own cost price, not as the sum of its ingredients.",
    invoice_err: "Could not read prices from supplier invoices",
    recipes_err: "Could not read recipes from Syrve", cost_err: "Could not read ingredient prices", no_dishes: "No dishes found",
    flat_note: "Everything reduced to raw ingredients and summed. The most expensive ingredient is on top.", tm_mode: "Test mode", tm_off: "Leave test mode", tm_tag: "test", tm_note: "Test mode: change amounts, prices or ingredients and see what happens. Nothing is sent to Syrve or saved — press the button again and every change is gone.", tm_tree_note: "Changing a semi-finished product's amount changes its ingredients in proportion. ✕ — remove, ↺ — restore.", tm_was: "was", tm_same: "unchanged", tm_pp: "pp", tm_added: "added", tm_remove: "Remove", tm_restore: "Restore", tm_search: "+ Add an ingredient: search Syrve", tm_none: "Nothing found", tm_noprice: "price?", tm_dlprice: "price in the app",
    nd_new: "New dish", nd_edit: "New dish — edit", nd_tag: "new", nd_s_name: "Name", nd_s_group: "Category", nd_s_items: "Ingredients", nd_s_price: "Price", nd_name: "Dish name", nd_name_req: "Enter a name", nd_name_dup: "A dish with this name is already in Syrve", nd_group_req: "Choose a category", nd_next: "Next", nd_back: "Back", nd_to_price: "Go to price", nd_add: "Add ingredient", nd_items_empty: "No ingredients yet", nd_items_req: "Add at least one ingredient", nd_qty_req: "Enter an amount", nd_price_req: "Enter a price for {name}", nd_save_item: "Save", nd_cancel: "Cancel", nd_search: "Search a product in the Syrve base", nd_min: "Lowest price (profit 0)", nd_suggest: "Suggested ({m}% margin)", nd_use: "Use this price", nd_loss: "At this price the dish loses money", nd_price_bad: "Enter a price", nd_save: "Save dish", nd_delete: "Delete dish", nd_close: "Close", nd_note: "Kept in the Dashboard only — nothing is sent to Syrve; add the real dish in Syrve by hand. Ingredient prices are as of the day they were added.", nd_dl_hint: "empty = price + 4 ₾", nd_one: "for 1 unit",
    rc_one: "Download as Word", rc_sel: "Download selected", rc_all: "Download all", rc_tick_first: "Tick some dishes first", rc_tick: "Tick", rc_tick_all: "Tick all", rc_title: "Recipes as Word", rc_n: "{n} recipes", rc_download: "Download Word file", rc_note: "You can change the title and any ingredient name. A new ingredient name shows on every card and is remembered; an empty field = the name from Syrve. Packaging is left out of the file.", rc_skipped: "No recipe — left out of the file", rc_done: "Downloaded: {n} recipes", rc_none: "None of these dishes has a recipe", rc_file: "recipes",
    semi_open_all: "Open all", semi_close_all: "Close all", tree_note: "▸ / ▾ — open / close a semi-finished product. Prices: Syrve cost price.",
    rent: "Rent", utilities: "Utilities", internet: "Internet", salaries: "Salaries",
    program: "Program service", cleaning: "Cleaning", outsourcing: "Outsourcing",
    category: "Category", amount: "Amount", due_day: "Due day", status: "Status", comment: "Comment",
    paid: "Paid", unpaid: "Unpaid", total: "Total", per_month: "per month",
    paid_this_month: "Paid this month", left_to_pay: "Left to pay", next_due: "Next payment",
    add_category: "Add category", add: "Add", export: "Export to Excel", name: "Name",
    delete: "Delete", confirm_delete: "Delete this?", none: "—", day: "Day",
    fixed_sub: "One list for every month. “Paid” starts over at the beginning of each month. A line with linked employees takes their salaries from the bank; add anyone not paid by bank to the same line by name.",
    fx_bank: "from the bank", fx_typed: "typed", fx_old: "No name — not counted", fx_need_name: "Type a name so that it counts", fx_in_bank: "Already counted from the bank", fx_no_salary: "No salary in the bank this month — the typed amount counts", fx_approx: "approx.",
    sal_failed: "Bank salaries couldn't be loaded — the typed amounts are used",
    fx_provider: "Provider", fx_providers_n: "{n} providers", fx_add_provider: "+ provider", fx_name_ph: "person / company",
    fx_account: "Account number", fx_iban: "Account number (IBAN)", fx_pid: "Tax ID or personal number", fx_acc_n: "{k}/{n} accounts",
    fx_files: "Files", fx_upload: "+ PDF", fx_rename: "Rename", fx_uploading: "Uploading…",
    fx_only_pdf: "PDF files only", fx_too_big: "The file is larger than 10 MB", fx_partly: "{k}/{n} paid",
    every_month_on: "every month on day", overdue: "Overdue",
    goods: "Goods", jars: "Jars", packaging: "Packaging", other: "Other", type: "Type", date: "Date",
    month: "Month", var_sub: "Cost of goods and extra costs (jars, packaging).",
    no_entries: "No entries yet", month_total: "Month total",
    today_income: "Today's income", orders: "Orders", avg_check: "Average check",
    by_payment: "By payment type", by_hour: "By hour", refresh: "Refresh",
    updated: "Updated", live_sub: "Data from Syrve, refreshes every 2 minutes.",
    range_sub: "Data from Syrve for the chosen dates.", income_range: "Income", by_day: "By day",
    by_hour_avg: "By hour · average per day", days_with_sales: "{n} days with sales",
    avg_by_day: "Average check · by day", avg_by_hour: "Average check · by hour",
    avg_all_days: "all days together", avg_no_marketing: "without marketing", orders_n: "{n} orders",
    by_weekday: "Average by weekday", wd_sub: "days with sales · today's unfinished day not counted",
    wd_tip: "{d}: {v} · {n} day(s) · avg {o} orders · avg check {c}", wd_none: "{d}: no sales day in this period",
    wdays_full: ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    peak1: "1st peak", peak2: "2nd peak", lowest: "Lowest",
    pick_today: "Today", pick_yesterday: "Yesterday", pick_week: "This week", pick_month: "This month", pick_last_month: "Last month", pick_6m: "6 months", pick_12m: "12 months",
    pick_end: "Choose the last day", wdays: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    pay_click: "Click a type to see every payment", order_no: "Order #", customer: "Customer", cashier: "Cashier",
    products: "Products", waybill: "Waybill (rs.ge)", by_customer: "By customer", close: "Close",
    wb_found: "Waybill", wb_missing: "Not found on rs.ge", wb_diff: "amount differs", wb_none: "Waybill",
    wb_of: "{a} of {b} with a waybill", no_orders: "No payments", not_income: "Not counted in income · at menu price",
    at_menu_price: "at menu price", wo_note: "write-off act · at cost · {n} act(s)",
    split_line: "sales {a} · marketing {b} · write-offs {c}", wo_error: "Could not read the write-off acts from Syrve",
    wo_acts: "acts", act_no: "Act №", store: "Store", comment: "Comment", no_acts: "No acts in this period", items_col: "Products",
    wb_uploaded: "Uploaded", wb_not_uploaded: "Not uploaded", time: "Time", more_items: "{n} more",
    cash: "Cash", card: "Card", credit: "Credit",
    income: "Income", fixed: "Fixed", variable: "Variable", profit: "Profit",
    this_month: "This month", last_month: "Last month", profit_this_month: "Profit this month",
    monthly_sub: "Income from Syrve. Profit = income − food − write-offs − fixed − variable − app costs. Click a month to see write-offs, Wolt, Glovo and Bolt.",
    writeoffs: "Write-offs", wo_spoiled: "Spoiled products", wo_expired: "Expired products", wo_marketing: "Marketing", wo_load_failed: "Write-offs couldn't be loaded from Syrve — not subtracted from profit",
    vat_sales: "VAT on sales", vat_inside: "already inside the income", vat_word: "VAT", vat_after_short: "after VAT", vat_after: "Profit after VAT",
    vat_note: "VAT on sales = income − income ÷ 1.18. The VAT paid on purchases is not taken off here, so this is not the VAT to pay, and the real result may be better. The accountant works out the exact amount.",
    apps_cost: "App costs", ap_title: "Delivery services", ap_approx: "approx.", ap_total: "Total",
    ap_sales: "Sales in Syrve", ap_deducted: "Kept by the apps", ap_left: "Left for us", ap_of_sales: "{p}% of sales", ap_head_inv: "By the invoices",
    ap_gross: "Sales at full price", ap_promo: "Our own discounts", ap_net: "Sales after discounts",
    ap_k_takeaway: "Takeaway commission", ap_k_delivery: "Delivery commission", ap_k_plus: "Wolt+ / Prime / Bolt Plus", ap_k_commission: "Commission",
    ap_k_adds: "Commission for additions", ap_k_ads: "Ads and marketing", ap_k_campfee: "Campaign fee", ap_k_credits: "Credits for customers",
    ap_k_refund: "Refunds and corrections", ap_k_platform: "Platform fee", ap_k_share: "The app's share of campaigns (paid back)", ap_k_other: "Other",
    ap_adds: "Items added to orders later", ap_billed: "Deducted by invoices", ap_vat: "of which VAT", ap_est: "Days without an invoice ({p}%)", ap_est_days: "{d} days, sales {s}",
    ap_cost: "Deducted in total", ap_pct: "Share of sales", ap_payout: "To be transferred by invoices", ap_cash: "Already received in cash",
    ap_none: "We have no app invoices for this month — they are complete from {m}. App costs are not subtracted from this month's profit.",
    ap_invoices: "Invoice check", ap_inv_hint: "Green: Syrve, the invoice and the bank agree (a difference under 1 ₾ counts as agreeing).",
    ap_app: "App", ap_period: "Period", ap_c_inv: "Invoice", ap_c_syrve: "Syrve", ap_c_ded: "Deducted", ap_c_pay: "To transfer", ap_c_bank: "Bank", ap_c_state: "Result",
    ap_s_good: "Agrees", ap_s_wait: "Waiting for the money", ap_s_reading: "The bank is still being read", ap_s_diff: "Difference {d}", ap_s_late: "The money isn't in the bank", ap_s_nobank: "Sales agree, the bank couldn't be checked",
    ap_s_nosyrve: "No Syrve data", ap_corr: "Correction", ap_nothing_due: "nothing to transfer", ap_more_inv: "more in the invoice", ap_more_syrve: "more in Syrve", ap_with: "{n} invoices together",
    ap_orders: "Show the orders", ap_orders_hide: "Hide", ap_only_inv: "In the invoice, not in Syrve", ap_only_syrve: "In Syrve, not in the invoice", ap_changed: "Different amount",
    ap_orders_same: "Every order agrees — the difference is in the invoice's own total.", ap_orders_note: "Orders are compared by day, time and amount, so similar orders could rarely be mixed up.", ap_orders_nofile: "This invoice came without a list of orders.",
    ap_outside: "Sales not in Syrve — not subtracted from profit", ap_outside_note: "In this month the apps' sales are missing from Syrve (and from the income), fully or partly — the integration was switched on in early July. So what the apps kept on them is not subtracted from profit and is shown only for information.", ap_s_part: "The money came; these sales aren't in Syrve",
    ap_reading: "Reading invoices: {d} / {n}", ap_failed: "Invoices that couldn't be read: {n} — their days are estimated.", ap_load_failed: "App costs couldn't be loaded — not subtracted from profit",
    ap_bank_reading: "Bank transfers are still being read (done up to {d}).", ap_bank_unseen: "{a}: no transfer from this app is seen in the connected accounts.", ap_wolt_share: "Wolt's own share of joint campaigns isn't in its invoices, so it can't be shown; Bolt's is.",
    monthly_note: "Profit = income − food cost (Syrve cost price) − write-offs (spoiled, expired and marketing, at cost) − fixed − variable costs − app costs (what Wolt, Glovo and Bolt deduct by invoice). A day without an invoice yet is counted with that app's average percent and marked 'approx.'. Our own discounts are not subtracted again — Syrve's sales are already after them. 'Goods' in Variable costs is not subtracted again — it is already in the food cost. Fixed cost for every month uses the current fixed cost list. Lines with linked employees use that month's salaries from the bank; the current month is estimated from last month.",
    food_cost: "Food cost",
    cost_fallback: "Syrve's cost price isn't available — 'goods' from Variable costs is subtracted instead.",
    income_by_month: "Income by month",
    total_owed: "Total owed", suppliers: "Suppliers", supplier: "Supplier", owed: "Owed",
    debts_sub: "rs.ge waybills − returns − BOG / TBC transfers. A transfer goes to a supplier by identification code; one without a code by exact name, by a similar name only after you confirm. Bank fees don't count.", search: "Search",
    no_debts: "No debts",
    platform: "Platform", rating: "Rating", reviews: "Reviews", latest: "Latest",
    ratings_sub: "Delivery app ratings. Enter the numbers from each app.", history: "History",
    wolt: "Wolt", glovo: "Glovo", bolt: "Bolt Food", no_rating: "No rating yet", vs_prev: "vs previous",
    working_today: "Working today", calendar: "Calendar", shift: "Shift", on_shift: "On shift",
    finished: "Finished", not_arrived: "Not arrived yet", nobody_today: "No shifts today",
    employees_sub: "Salaries come from the bank (comment „ხელფასი“). Role, dates, schedule and overtime are typed in by hand.",
    sal_found: "Found in the bank", sal_found_sub: "These people were paid „ხელფასი“ but aren't in the list.", sal_add: "Add", sal_ignore: "Ignore", sal_restore: "Restore",
    sal_ignored: "Ignored", sal_last: "Last salary", sal_count: "Transfers", sal_sum: "Total", sal_line: "Fixed-cost line", sal_no_line: "— not chosen —",
    sal_paid: "From the bank", sal_none: "No salary was paid this month.", sal_other_months: "Other months", sal_bank: "Bank", sal_purpose: "Comment", sal_added: "Added — choose the role and the cost line", sal_added_off: "Added as inactive — the last salary is over 2 months old", prev: "‹", next: "›",
    employee: "Employee", role: "Role", pay_type: "Pay", pay_hour: "Hourly", pay_shift: "Per shift", pay_month: "Monthly",
    rate: "Rate", pid: "Personal ID", iban: "Account (IBAN)", count_from: "Counted from", active: "Active", inactive: "Inactive",
    emp_list: "Employees", add_emp: "+ Employee", emp_deactivated: "Has shifts — switched off, history kept",
    emp_hint: "Pay: hourly = hours × rate, per shift = working days × rate, monthly = the full amount every month. \"Counted from\" is the date salary and transfers count from (empty = all). Bank transfers are matched by personal ID or account automatically. \"Fixed-cost line\": the salary counts in that line from the bank. Type anyone not paid by bank into the same line in Fixed costs, by name.",
    day_shifts: "Shifts", add_shift: "+ Shift", from_t: "From", to_t: "To", hours: "Hours", overtime: "Overtime", note: "Note",
    month_summary: "Month total", shifts_n: "Shifts", days_n: "days", click_day: "Click a day to enter its shifts", starts: "Starts",
    add_emp_first: "First add an employee in the list below.", bad_time: "Type the time like 09:00",
    days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    months: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    daily_tasks: "Daily tasks", overall_tasks: "Overall tasks", task: "Task",
    assignee: "Assignee", due: "Due", done_today: "Done today", tasks_sub: "The daily list starts over every day.",
    needs_check: "Needs to check", open_tasks: "Open tasks", done: "Done", no_tasks: "No tasks yet",
    syrve_error: "Couldn't get data from Syrve", loading: "Loading…",
    demo: "Demo mode — sample data, nothing is saved.",
    main: "Main", app_name: "Focacceria", open: "Open", profit_month: "Profit this month",
    profit_so_far: "Profit so far", fx_days: "{d} / {n} days", expected_profit: "Expected profit at month end",
    expected_how: "approx.: at the pace of sales so far, with the whole fixed costs", supplier_debts: "Owed to suppliers",
    debts_not_in_profit: "not taken off the profit: the food is already in the food cost",
    fx_by_day_note: "In the running month fixed costs count by day: the month's amount × days so far ÷ days of the month. Expected profit: income, food cost, write-offs and app costs at the same pace for the whole month, variable costs as typed, fixed costs whole.",
    expenses: "expenses", left_to_pay_all: "Left to pay", debts_short: "debts", fixed_short: "fixed",
    variable_short: "variable", avg_rating: "Rating", average: "average", vs_last_month: "vs last month",
    load_failed: "Couldn't load", unpaid_total: "Unpaid", today: "Today",
    dv_main_hint: "This amount is shown on the Main page",
    wb_count: "waybills", returns_col: "Returns",
    cat_other: "Other expenses",
    who_q: "Who is this?", comment_ph: "Comment (e.g. rent, repairs)…",
    rsge_not_connected: "rs.ge isn't connected: Cloudflare needs RSGE_SERVICE_USER and RSGE_SERVICE_PASSWORD.",
    rsge_need_start: "In Bank settings below, set the start date — waybills and transfers are both counted from it.",
    rsge_loading: "Loading rs.ge waybills… {a} / {b} months", rsge_no_returns: "rs.ge has no “return” waybill type — returns aren't subtracted.",
    paid_bank: "Paid (bank)", tax_id: "Tax ID",
    recipient: "Recipient",
    last: "last",
    confirm: "Confirm",
    bank: "Bank", last_sync: "Last sync",
    bank_settings: "Bank settings", history_from: "History from", bog_accounts: "BOG accounts (IBAN, one per line)",
    save: "Save", tbc_auto: "TBC GEL accounts are read automatically", payments_loaded: "payments",
    ignored: "skipped", bank_not_connected: "Bank not connected",
    bank_secrets_hint: "Add these Secrets in Cloudflare: BOG_CLIENT_ID, BOG_CLIENT_SECRET and/or TBC_CLIENT_ID, TBC_CLIENT_SECRET.",
    need_start: "In Bank settings below, set the date waybills and transfers are counted from, and your BOG accounts.",
    history_note: "rs.ge waybills and bank transfers are both counted from this date. Taxes, transfers between your own accounts and bank fees are skipped automatically.",
    loading_history: "Loading bank history…",
    err_tbc_test_keys: "These are TBC test keys (from developers.tbcbank.ge) — they never work on real accounts. You need keys from TBC Business Internet Banking: API Integration → new integration → permission “View transaction history and statements”. Client ID → TBC_CLIENT_ID, Client Secret → TBC_CLIENT_SECRET.",
    err_tbc_unknown_id: "TBC doesn't recognise this Client ID (also tried swapped). Create a new integration in TBC Business Internet Banking (API Integration, confirmed by SMS) and paste the new Client ID and Secret in Cloudflare.",
    err_tbc_bad_keys: "TBC rejects these keys. Check that the integration is active and confirmed by SMS, and that the linked user is active and has the “view history” permission. Test keys (from developers.tbcbank.ge) never work on real accounts: you need keys from TBC Business Internet Banking (API Integration → new integration).",
    err_tbc_down: "TBC's server isn't answering right now — the app will try again by itself.",
    note_tbc_swapped: "The Client ID and Secret are swapped in Cloudflare — the app fixes this automatically, but it's better to swap them back.",
    dt_debts: "Debts",
    dt_nowb: "Without a waybill",
    dt_problems: "Problems",
    dt_over: "Overpaid",
    dt_exp: "Expenses",
    ex_total: "Expenses total", ex_total_hint: "bank + cards + cash taken from the register", ex_cash: "Cash (Syrve)", ex_fees: "Bank fees",
    ex_apart: "Not in the total", ex_own: "between our own accounts", ex_collection: "collection", ex_off: "marked „not an expense“",
    ex_all_banks: "All sources", ex_all_types: "All types", ex_all_cards: "All cards",
    ex_k_transfer: "Transfer", ex_k_card: "Card", ex_k_fee: "Bank fee", ex_k_cash: "Cash pay-out", ex_k_collection: "Collection", ex_k_own: "Own transfer", ex_k_off: "Not an expense",
    ex_date: "Date", ex_to: "To whom / what for", ex_type: "Type", ex_source: "Source", ex_acc: "Account / card",
    ex_mark: "—", ex_mark_id: "This payment — not an expense", ex_mark_rk: "The whole recipient — not an expense", ex_unmark: "↩ count it again",
    ex_by_id: "this payment", ex_by_rk: "whole recipient", ex_card_name: "Card name (e.g. who holds it):", ex_name: "Name",
    ex_pending: "Reading {n} cash shift(s) from Syrve…", ex_cash_err: "Could not read the Syrve cash register",
    ex_none: "Nothing in this period", ex_bank_note: "BOG shows today's payments the next day. Bank data refreshes with the Debts tab's sync.",
    ex_who: "Who", ex_shifts: "{n} cash shift(s)", ex_purchase: "purchase day", ex_counted: "Counted", ex_yes: "yes", ex_no: "no",
    col_waybills: "Waybills",
    transfers: "Transfers",
    paid_all: "Paid",
    manual_paid: "Outside the bank", by_account: "By account", acc_unknown: "account not known yet (being read from the bank)", show_account: "Show the account",
    rs_confirmed: "confirmed on rs.ge",
    undo: "Undo",
    debt_ok: "No transfer — the debt is confirmed",
    how_code: "by code", how_name: "by exact name", not_this: "Not this supplier's",
    how_dec: "your decision",
    showing_tx: "Showing {a} of {b} transfers",
    st_over: "Overpaid",
    st_problem: "Problem",
    st_debt_ok: "Debt confirmed",
    only_these: "only these transfers",
    nw_open: "Transfers without a waybill",
    nw_open_hint: "The recipient's code is on no waybill and its name looks like no supplier",
    nw_wait: "Waiting for a waybill",
    nw_wait_hint: "The waybill is being created — once rs.ge has one with this code, the transfers count automatically",
    other_hint: "No waybill — doesn't change any supplier's debt",
    code_ph: "Identification code",
    pr_name: "Name matches, code doesn't",
    pr_name_hint: "Counts only after you confirm a version",
    versions: "Versions",
    no_version: "No version — type the code",
    none_of_these: "None of these",
    pr_none: "No transfer at all",
    pr_none_hint: "Suppliers with waybills but not a single transfer",
    looks_like: "Looks like:",
    see_above: "see above",
    type_manually: "Type it in",
    confirm_debt: "No transfer — I confirm the debt",
    over_hint: "Suppliers you paid more than their waybills.",
    excess: "Excess",
    scope_q: "Which transfers to “{name}” does this apply to?",
    scope_all: "All of this recipient's (future too)",
    scope_once: "Only these {n} transfers",
    code_q: "The supplier's identification code (as on the waybill)",
    code_next: "Next",
    code_unknown: "No waybill has code {code} yet. What is happening?",
    opt_wait: "The waybill is being created",
    opt_never: "There will be no waybill → other expense",
    opt_find: "Find the waybills",
    opt_none: "There is no waybill → other expense",
    manual_code: "Recipient code, if you pay them under another code",
    manual_pay: "Payment outside the bank (e.g. cash)",
    manual_need: "Type a code or an amount", tx_n: "transfers",
    dt_cards: "Card payments", how_card: "by card",
    cd_open: "Card payments to confirm",
    cd_open_hint: "Count only after you confirm. Suggested: a waybill with the same amount (any date, nearest first)",
    cd_confirmed: "Confirmed",
    cd_confirmed_hint: "confirmed payments are in “Debts”, in the supplier's details",
    cd_shop: "Shop", cd_card: "Card", cd_bought: "Purchase day", cd_payments: "Payments",
    cd_shop_n: "{n} unconfirmed payments at this shop",
    cd_pick: "— choose a supplier —", cd_pick_need: "Choose a supplier",
    cd_by_amount: "Waybill with the same amount", cd_by_name: "Name looks like", cd_all_sellers: "All suppliers",
    cd_no_wb: "No waybill with this amount yet",
    cd_days: "{n} days apart", cd_same_day: "same day",
    cd_wb: "Waybill", cd_wait_wb: "No waybill yet",
    cd_scope_all: "All from this shop (future too)", cd_scope_once: "Only this payment",
    cd_scope_q: "Which payments at “{name}” does this apply to?",
    how_cardauto: "by card, automatically",
    cd_incl_hint: "Paid includes card payments",
    cd_auto_off: "Automatic match turned off",
    one_pick: "This transfer", one_tx: "only this transfer",
    one_q: "Who is this one transfer for?",
    comment_opt: "Comment (optional)", purpose: "Purpose",
    pr_purpose: "Purpose names a supplier",
    pr_purpose_hint: "The transfer went to someone else, but its purpose names a supplier (e.g. “advance for შპს ძმები”) — counts after you confirm",
    pr_purpose_none: "{n} transfer(s) name this supplier in the purpose — see above",
    cd_other: "Other expenses (card)",
    cd_none_hint: "{n} card payment(s) may belong to this supplier — see “Card payments”",
    wb_open: "Show the products", wb_loading: "Reading from rs.ge…", wb_nf: "rs.ge has no waybill with this number", wb_err: "Couldn't read the products", wb_retry: "Try again",
    wb_empty: "No products on this waybill", wb_product: "Product", wb_qty: "Quantity", wb_price: "Price", wb_sum: "Sum", wb_diff: "Sum of the products",
    df_only: "Showing only:", df_all: "Show all", df_back: "Back to debts", df_also: "Also:", df_empty: "Nothing left to decide here for this supplier", df_go: "Show the cause",
  },
};

const store = {
  get(k) { try { return localStorage.getItem(k); } catch (_) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (_) {} },
  del(k) { try { localStorage.removeItem(k); } catch (_) {} },
};

// ====================== state ======================
const S = {
  lang: store.get("dash_lang") || "ka",
  tab: null,
  views: {},         // each tab's own box (tabView)
  data: {},          // fixed, variable, ratings, tasks
  dataAt: {},        // when each was loaded (browser time)
  version: {},       // … its version: the server refuses a save made from an older copy
  loadedAt: {},      // … and the server time of that load (keeps bot-added tasks on save)
  syrve: {},         // live, monthly, debts, employees:<month>
  varMonth: ymNow(),
  empMonth: ymNow(),
  empDay: "",                                      // Employees: the day whose shifts are being edited
  debtQuery: "",
  debtTab: store.get("dash_debt_tab") || "debts",  // debts | nowb | problems | over
  debtOpen: "",                                    // Debts: the open row ("s:<code>" supplier, "r:<recipient>" recipient)
  debtFocus: null,                                 // Debts: { tin, q } — „ბარათით“ / „პრობლემები“ show only this supplier (q: the search to bring back)
  debtWb: new Set(),                               // Debts: the waybills whose products are open ("<place>|<number>")
  wbGoods: {},                                     // … and their products, by number and amount (promises)
  liveTimer: null,
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const t = k => (T[S.lang][k] ?? T.en[k] ?? k);

// ====================== small helpers ======================

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }
function n(v) { const x = Number(v); return Number.isFinite(x) ? x : 0; }
function money(v, opts = {}) {
  const x = n(v);
  const s = Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 2 }).replace(/,/g, " ");
  return (x < 0 ? "−" : "") + s + (opts.noCur ? "" : " " + CURRENCY);
}
function compact(v) {
  const x = Math.abs(n(v));
  if (x >= 1e6) return (n(v) / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
  if (x >= 1e3) return (n(v) / 1e3).toFixed(1).replace(/\.0$/, "") + "K";
  return String(Math.round(n(v)));
}
function pad(x) { return String(x).padStart(2, "0"); }
function todayISO() { const d = new Date(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; }
function ymNow() { return todayISO().slice(0, 7); }
function ymShift(ym, delta) {
  const [y, m] = ym.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
}
function monthLabel(ym, short = false) {
  const [y, m] = ym.split("-").map(Number);
  const name = t("months")[m - 1];
  return short ? `${name.slice(0, 3)} ${String(y).slice(2)}` : `${name} ${y}`;
}
function hhmm(s) { return s && s.length >= 16 ? s.slice(11, 16) : ""; }
function toast(msg, ms = 1800) {
  const el = $("#toast");
  el.textContent = msg; el.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (el.hidden = true), ms);
}

// ====================== API ======================
// Uses the same login as PriceCheck (a cookie), so no token is kept here.
async function request(url, opts = {}) {
  const res = await fetch(url, {
    method: opts.method || "GET",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const body = await res.json().catch(() => ({}));
  return { res, body };
}
async function api(path, opts = {}) {
  if (DEMO) return demoApi(path, opts);
  const { res, body } = await request(API + path, opts);
  if (res.status === 401) { showLogin(); throw new Error("unauthorized"); }
  if (body.error === "must_change_password") { showNewPassword(); throw new Error("unauthorized"); }
  if (!res.ok) throw Object.assign(new Error(body.error || ("HTTP " + res.status)), { status: res.status, by: body.by });
  return body;
}

const DEFAULTS = {
  fixed: () => ({ categories: FIXED_PRESETS.map(k => ({ id: uid(), key: k, name: "", amount: 0, dueDay: "", comment: "", paid: {}, items: [] })) }),
  variable: () => ({ entries: [] }),
  ratings: () => ({ entries: [] }),
  tasks: () => ({ daily: [], overall: [] }),
  staff: () => ({ employees: [], shifts: [] }),
  delivery: () => ({ wolt: "", glovo: "", bolt: "" }),
  newdishes: () => ({ dishes: [] }),
  recipenames: () => ({ titles: {}, products: {} }),
};

async function loadData(key) {
  // tasks also come from the Telegram bot, so re-read them when no edit is waiting to be saved
  const stale = key === "tasks" && !DEMO && !saveTimers[key] && Date.now() - (S.dataAt[key] || 0) > 30000;
  if (S.data[key] && !stale) return S.data[key];
  // the open tab and the tasks sidebar may ask at the same moment: one request for both
  return loading[key] || (loading[key] = readData(key).finally(() => { delete loading[key]; }));
}
async function readData(key) {
  const before = edits[key];
  const r = await api("/data/" + key);
  if (S.data[key] && edits[key] !== before) return S.data[key]; // changed here meanwhile: ours is newer
  const value = r.value || DEFAULTS[key]();
  // tasks are re-read while a tab may hold the list: refill the same object, so its later edits are saved too
  if (key === "tasks" && S.data[key]) Object.assign(S.data[key], value); else S.data[key] = value;
  S.dataAt[key] = Date.now();
  S.loadedAt[key] = r.at || "";
  S.version[key] = r.version;
  return S.data[key];
}

const saveTimers = {}, loading = {}, edits = {};
const PAGE_ID = Date.now().toString(36) + Math.random().toString(36).slice(2); // two quick saves from this page are not a conflict
const saveBody = key => ({ value: S.data[key], loadedAt: S.loadedAt[key] || "", version: S.version[key], page: PAGE_ID });
// somebody else saved this list after it was loaded here: show theirs, and say that the last change has to be made again
async function onConflict(key, by) {
  clearTimeout(saveTimers[key]); delete saveTimers[key];
  S.dataAt[key] = 0;
  if (key !== "tasks") delete S.data[key]; // tasks refill the same object (readData)
  toast(t("conflict")(by), 9000);
  await loadData(key);
  await render();
  if (key === "tasks" && window.TasksSide) TasksSide.draw();
}
function saveData(key) {
  edits[key] = (edits[key] || 0) + 1;
  S.dataAt[key] = Date.now();
  if (key === "tasks" && window.TasksSide) TasksSide.draw();
  clearTimeout(saveTimers[key]);
  saveTimers[key] = setTimeout(async () => {
    delete saveTimers[key];
    if (!S.data[key]) return; // being loaded again after a conflict
    try {
      const r = await api("/data/" + key, { method: "PUT", body: saveBody(key) });
      if (r && r.version) S.version[key] = r.version;
      toast(t("saved"));
    } catch (e) {
      if (e.message === "conflict") return onConflict(key, e.by).catch(() => {});
      toast(t("save_failed") + ": " + e.message);
    }
  }, 500);
}

// a tick made just before leaving the page (e.g. Main → the full tasks list) is still sent
window.addEventListener("pagehide", () => {
  if (DEMO || !saveTimers.tasks) return;
  clearTimeout(saveTimers.tasks); delete saveTimers.tasks;
  fetch(API + "/data/tasks", { method: "PUT", credentials: "same-origin", keepalive: true, headers: { "Content-Type": "application/json" },
    body: JSON.stringify(saveBody("tasks")) }).catch(() => {});
});

// The tasks sidebar (tasks-side.js) works on the same copy as the tabs. After a tick there, the tab that
// shows the same tasks is drawn again, keeping what was being typed in its forms.
function showTasksSide(on) {
  if (!window.TasksSide) return;
  TasksSide.use({ load: () => loadData("tasks"), save: () => {
    saveData("tasks");
    if (S.tab !== "tasks" && S.tab !== "main") return;
    const typed = $$("#addDaily input, #addOverall input").map(i => i.value);
    render().then(() => $$("#addDaily input, #addOverall input").forEach((i, k) => { if (typed[k]) i.value = typed[k]; }));
  } });
  TasksSide.show(on, { lang: S.lang, href: PAGE === "main" ? "/dashboard/" + location.search + "#tasks" : "#tasks" });
}

// the assistant's icon and chat (assistant.js), when it is switched on at the server
function showAssistant(on) {
  if (window.Assistant) Assistant.show(!!(on && S.assistant), { lang: S.lang, role });
}

// salaries seen in the bank (salaries.js); on failure { people: [], error } — the typed amounts are used then
async function loadSalaries(fresh = false) {
  if (S.sal && !S.sal.error && !fresh && Date.now() - S.sal._got < 10 * 60e3) return S.sal;
  try { S.sal = { ...(await api("/salaries")), _got: Date.now() }; }
  catch (e) { S.sal = { people: [], error: e.message || "error" }; }
  return S.sal;
}
const salLinks = (staff, sal) => Salaries.link(staff, sal && sal.people);

async function loadSyrve(name, query = "", fresh = false) {
  const cacheKey = name + query;
  if (S.syrve[cacheKey] && !fresh) return S.syrve[cacheKey];
  const sep = query ? "&" : "?";
  const r = await api(`/syrve/${name}${query}${fresh ? sep + "fresh=1" : ""}`);
  S.syrve[cacheKey] = r;
  return r;
}

// ====================== export ======================
function exportXlsx(filename, sheetName, rows) {
  if (!window.XLSX) { toast("Excel library not loaded"); return; }
  const ws = XLSX.utils.aoa_to_sheet(rows);
  ws["!cols"] = rows[0].map((_, i) => ({ wch: Math.max(10, ...rows.map(r => String(r[i] ?? "").length + 2)) }));
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, sheetName.slice(0, 31));
  XLSX.writeFile(wb, filename);
}

// ====================== bar chart (single series) ======================
// Colours the highest bar green, the second highest yellow and the lowest red (point.cls);
// the point at index `skip` (today's unfinished hour) is left out.
// skipEmpty: bars marked `empty` (e.g. an hour without orders) are not ranked either.
function markPeaks(points, skip = -1, skipEmpty = false) {
  const idx = points.map((_, i) => i).filter(i => i !== skip && !(skipEmpty && points[i].empty)).sort((a, b) => points[b].value - points[a].value);
  if (idx.length < 2) return points;
  points[idx[0]].cls = "peak1";
  points[idx[idx.length - 1]].cls = "low";
  if (idx.length > 2) points[idx[1]].cls = "peak2";
  return points;
}
const peakLegend = () => `<div class="hl-legend">${["peak1", "peak2", "lowest"].map(k => `<span><i class="${k === "lowest" ? "low" : k}"></i>${esc(t(k))}</span>`).join("")}</div>`;

// points: [{label, value, tip, text, cls}]; with text on any point, every bar shows its text instead of the peak value
function barChart(points, { height = 220, highlightLast = false, width = 720 } = {}) {
  // many bars: texts sit in two fixed rows above the chart, neighbours alternating, so they never overlap
  const texts = points.some(p => p.text), stagger = texts && points.length > 6;
  const W = Math.max(280, Math.round(width)), H = height, padL = 44, padR = 8, padT = stagger ? 42 : 18, padB = 26;
  const max = Math.max(1, ...points.map(p => p.value));
  const step = niceStep(max / 4);
  const top = Math.ceil(max / step) * step;
  const innerW = W - padL - padR, innerH = H - padT - padB;
  const band = innerW / Math.max(1, points.length);
  const bw = Math.min(24, band * 0.6);
  const y = v => padT + innerH - (Math.max(0, v) / top) * innerH;

  let grid = "", axis = "";
  for (let v = 0; v <= top + 1e-9; v += step) {
    grid += `<line x1="${padL}" x2="${W - padR}" y1="${y(v)}" y2="${y(v)}"/>`;
    axis += `<text x="${padL - 8}" y="${y(v) + 4}" text-anchor="end">${compact(v)}</text>`;
  }
  const every = Math.ceil(points.length / 12);
  let bars = "", labels = "";
  points.forEach((p, i) => {
    const cx = padL + band * i + band / 2;
    const h = Math.max(0, padT + innerH - y(p.value));
    const x0 = cx - bw / 2, y0 = y(p.value), r = Math.min(4, h, bw / 2);
    const dim = highlightLast && i < points.length - 1 ? " dim" : "";
    const path = h > 0
      ? `M${x0},${y0 + h} L${x0},${y0 + r} Q${x0},${y0} ${x0 + r},${y0} L${x0 + bw - r},${y0} Q${x0 + bw},${y0} ${x0 + bw},${y0 + r} L${x0 + bw},${y0 + h} Z`
      : "";
    bars += `<rect class="hit" x="${padL + band * i}" y="${padT}" width="${band}" height="${innerH}" data-tip="${esc(p.tip ?? (p.label + ": " + money(p.value)))}" data-i="${i}"/>`;
    if (path) bars += `<path class="bar${dim}${p.cls ? " " + p.cls : ""}" data-i="${i}" d="${path}"/>`;
    if (i % every === 0) labels += `<text x="${cx}" y="${H - 8}" text-anchor="middle">${esc(p.label)}</text>`;
    if (p.text) {
      const max = Math.max(4, Math.floor(band * (stagger ? 1.9 : 1) / 8)), s = String(p.text);
      const shown = s.length > max ? s.slice(0, max - 1) + "…" : s, half = shown.length * 4; // ~8px a letter: keep it inside the chart
      bars += `<text class="val" pointer-events="none" x="${Math.min(Math.max(cx, half), W - half)}" y="${stagger ? (i % 2 ? 30 : 15) : y0 - 6}" text-anchor="middle">${esc(shown)}</text>`;
    }
  });
  // label only the highest bar
  let peak = "";
  if (points.length && !texts) {
    const pi = points.reduce((b, p, i) => (p.value > points[b].value ? i : b), 0);
    if (points[pi].value > 0) {
      const cx = padL + band * pi + band / 2;
      peak = `<text class="val" x="${cx}" y="${y(points[pi].value) - 6}" text-anchor="middle">${compact(points[pi].value)}</text>`;
    }
  }
  return `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img">
    <g class="grid">${grid}</g><g class="axis">${axis}${labels}</g>
    <line class="zero" x1="${padL}" x2="${W - padR}" y1="${y(0)}" y2="${y(0)}"/>
    <g>${bars}</g>${peak}</svg></div>`;
}
// inner width of a panel body, so chart text stays the same size on every screen
function panelWidth(half) {
  const v = $("#view");
  const cs = getComputedStyle(v);
  const inner = v.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const w = half && inner > 860 ? (inner - 20) / 2 : inner;
  return w - 34; // panel border + body padding
}
function niceStep(raw) {
  if (raw <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(raw)));
  const f = raw / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}
function wireChartHover(root) {
  const tip = $("#tooltip");
  $$(".chart .hit", root).forEach(h => {
    const bar = $(`.chart .bar[data-i="${h.dataset.i}"]`, h.closest("svg"));
    h.addEventListener("mousemove", e => {
      tip.innerHTML = h.dataset.tip.replace(/: (.*)$/, ": <b>$1</b>");
      tip.style.left = e.clientX + "px"; tip.style.top = e.clientY + "px"; tip.hidden = false;
      bar && bar.classList.add("hover");
    });
    h.addEventListener("mouseleave", () => { tip.hidden = true; bar && bar.classList.remove("hover"); });
  });
}

// ====================== shell ======================
function applyStatic() {
  document.documentElement.lang = S.lang;
  $$("[data-t]").forEach(el => (el.textContent = t(el.dataset.t)));
  $("#langBtn").textContent = S.lang === "ka" ? "EN" : "ქარ";
  document.title = PAGE === "main" ? t("app_name") : t("dashboard");
  if (!$("#tabs")) return;
  $("#tabs").innerHTML = TABS.map(k =>
    `<button class="tab" role="tab" data-tab="${k}" aria-selected="${k === S.tab}">${k === S.tab ? `<i class="thumb"></i>` : ""}<span>${esc(t("tab_" + k))}</span></button>`).join("");
  const act = $("#tabs [aria-selected=true]"), row = $("#tabs"); if (act) row.scrollLeft = act.offsetLeft - (row.clientWidth - act.offsetWidth) / 2;
  $$("#tabs .tab").forEach(b => b.addEventListener("click", () => { location.hash = b.dataset.tab; }));
}

let role = store.get("login_role") === "manager" ? "manager" : "ceo";
function pickRole(r) {
  role = r; store.set("login_role", r);
  $$("#loginRoles button").forEach(b => { b.classList.toggle("on", b.dataset.role === r); b.setAttribute("aria-pressed", String(b.dataset.role === r)); });
  $$("#login [name=username]").forEach(i => (i.value = r)); // so the browser remembers one password for each person
}
function showCard(id) {
  showTasksSide(false); showAssistant(false); $("#app").hidden = true; $("#login").hidden = false;
  $("#loginForm").hidden = id !== "loginForm"; $("#pwForm").hidden = id !== "pwForm";
  applyStatic(); $("#loginRoles").setAttribute("aria-label", t("role")); pickRole(role);
}
function showLogin() { showCard("loginForm"); $("#loginPass").focus(); }
// the first login with a password somebody else gave: nothing else opens until it is changed
function showNewPassword() { if (!$("#pwForm").hidden) return; $("#pwForm").reset(); $("#pwErr").hidden = true; showCard("pwForm"); $("#pwForm").elements.current.focus(); }
function showApp() { $("#login").hidden = true; $("#app").hidden = false; route(); }
async function enter() {
  const { body } = await request("/api/me");
  if (!body.user) return showLogin();
  pickRole(body.user.role); S.assistant = !!body.assistant;
  body.user.mustChange ? showNewPassword() : showApp();
}
async function logout() {
  if (!DEMO) { try { await request("/api/logout", { method: "POST", body: {} }); } catch (_) {} }
  S.data = {}; S.syrve = {}; S.sal = null; S.views = {}; $("#view").replaceChildren(); showLogin();
}

function route() {
  const tab = PAGE === "main" ? "main" : TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : TABS[0], moved = !!S.tab && S.tab !== tab;
  const draw = () => {
    S.tab = tab;
    clearInterval(S.liveTimer);
    applyStatic();
    if (moved) scrollTo(0, 0);
    const p = render();
    showTasksSide(true); showAssistant(true);
    return p;
  };
  moved && window.Motion ? Motion.go(draw) : draw();
}

// For the assistant (assistant.js): it may open an inner view of a tab. Views only, never a button that saves or sends.
window.AppPage = {
  openView(tab, v) {
    if (tab === "documents" && ["all", "out"].includes(v)) {
      S.docs = Object.assign(S.docs || newDocs(), { box: v, open: "", sel: new Set() });
      if (S.tab === "documents") render();
      return true;
    }
    if (tab !== "debts" || !DEBT_TABS.includes(v)) return false;
    S.debtTab = v; store.set("dash_debt_tab", v); S.debtOpen = ""; S.debtFocus = null; S.debtWb.clear();
    if (S.tab === "debts") render();
    return true;
  },
};

// Every tab draws into its own box and only the open tab's box is on the page: an answer that comes after
// the user went to another tab is drawn out of sight, and is there when they come back.
function tabView() {
  const host = $("#view");
  const box = S.views[S.tab] || (S.views[S.tab] = document.createElement("div"));
  if (!box.firstChild) box.innerHTML = `<div class="loading">${esc(t("loading"))}</div>`;
  if (host.firstChild !== box || host.childNodes.length > 1) host.replaceChildren(box);
  return box;
}

async function render() {
  const view = tabView();
  const renderers = { main: renderMain, fixed: renderFixed, variable: renderVariable, live: renderLive, monthly: renderMonthly,
    menu: renderMenu, debts: renderDebts, ratings: renderRatings, employees: renderEmployees, tasks: renderTasks, documents: renderDocuments };
  const demo = DEMO ? `<div class="notice">${esc(t("demo"))}</div>` : "";
  try {
    await renderers[S.tab](view, demo);
  } catch (e) {
    view.innerHTML = demo + `<div class="notice bad">${esc(t("syrve_error"))}: ${esc(e.message)}</div>`;
  }
}

function head(title, sub, actions = "") {
  return `<div class="section-head"><div><h2>${esc(title)}</h2>${sub ? `<div class="sub">${esc(sub)}</div>` : ""}</div><div class="actions">${actions}</div></div>`;
}
function card(label, value, hint = "", cls = "") {
  return `<div class="card ${cls}"><div class="label">${esc(label)}</div><div class="value num ${cls.includes("good") ? "good" : cls.includes("bad") ? "bad" : ""}">${value}</div>${hint ? `<div class="hint">${hint}</div>` : ""}</div>`;
}
function confirmDel() { return confirm(t("confirm_delete")); }

// "who works today" list — used by the Employees tab and by Main (the shifts typed in the Employees tab)
function whoWorksToday(staff, day = todayISO()) {
  const now = new Date();
  const nowHM = `${pad(now.getHours())}:${pad(now.getMinutes())}`;
  const byId = Object.fromEntries((staff.employees || []).map(e => [e.id, e]));
  const list = (staff.shifts || []).filter(s => s.day === day && byId[s.emp]).sort((a, b) => (a.from || "").localeCompare(b.from || ""));
  const statusOf = s => {
    if (nowHM < s.from) return `<span class="pill neutral">○ ${esc(t("starts"))} ${esc(s.from)}</span>`;
    if (s.to > s.from && nowHM >= s.to) return `<span class="pill neutral">✓ ${esc(t("finished"))} · ${esc(s.to)}</span>`;
    return `<span class="pill good">● ${esc(t("on_shift"))}</span>`;
  };
  const initials = name => String(name).split(/\s+/).filter(Boolean).slice(0, 2).map(x => x[0]).join("").replace(/[a-z]/g, c => c.toUpperCase()) || "?"; // Georgian letters stay as they are (no Mtavruli);
  const html = list.length ? `<div class="today-list">${list.map(s => { const e = byId[s.emp]; return `
    <div class="person"><div class="who"><span class="avatar">${esc(initials(e.name))}</span>
      <div><div><b>${esc(e.name || "?")}</b></div><div class="muted small">${esc(t("shift"))} ${esc(s.from)}–${esc(s.to)}${e.role ? " · " + esc(e.role) : ""}${s.note ? " · " + esc(s.note) : ""}</div></div></div>
      ${statusOf(s)}</div>`; }).join("")}</div>`
    : `<div class="empty">${esc(t("nobody_today"))}</div>`;
  return { html, count: list.length };
}

// totals shared by the cost tabs and Main
// one line in a month: the salaries of the employees linked to it (bank) + people typed by name, else the typed amount
function fxLine(c, links, ym = ymNow()) {
  return Salaries.line(links, c.id, fxProviders(c), ym, ymNow()) || { amount: fxAmount(c), paid: fxPaidAmount(c, ym), est: false, auto: false, emps: [], kinds: [], counts: null };
}
function fixedTotals(fx, links, ym = ymNow()) {
  const lines = fx.categories.map(c => fxLine(c, links, ym));
  const total = lines.reduce((a, x) => a + x.amount, 0), paid = lines.reduce((a, x) => a + x.paid, 0);
  return { total, unpaid: total - paid, paid, est: lines.some(x => x.est) };
}
function variableTotals(vr, ym = ymNow()) {
  const month = vr.entries.filter(e => (e.date || "").startsWith(ym)).reduce((a, e) => a + n(e.amount), 0);
  const unpaid = vr.entries.filter(e => !e.paid).reduce((a, e) => a + n(e.amount), 0); // unpaid from any month
  return { month, unpaid };
}

const WO_KINDS = ["spoiled", "expired", "marketing"];
// Profit for one month = income − food cost (Syrve's cost price of what was sold) − write-offs (spoiled, expired,
// marketing: Syrve's acts at cost, not part of the food cost) − fixed − variable − what the
// delivery apps keep (apps: the month from AppInvoices.month; null when there are no invoices that early).
// Supplier goods typed into Variable costs are left out when Syrve's food cost is known:
// that food is already in the food cost and would otherwise count twice.
// VAT is not taken off the profit; it is given beside it. Prices hold it already, so VAT on sales = income − income ÷ 1.18.
// The VAT paid on purchases is not known here: this is not the VAT to pay.
// The month that is still running (today is in it): its fixed costs count by day, so the profit so far is not lowered by
// rent that is not due yet; "expected" is the end of the month at the pace so far: income, food cost, write-offs and the
// apps' costs × days of the month ÷ days so far, variable costs as typed, fixed costs whole. Finished months: day and expected are null.
function monthDays(ym, today) {
  if (!today || today.slice(0, 7) !== ym) return null;
  const [y, mo] = ym.split("-").map(Number);
  return { day: Number(today.slice(8, 10)), days: new Date(Date.UTC(y, mo, 0)).getUTCDate() };
}
function monthProfit(m, fixedTotal, vr, apps = null, today = null) {
  const inMonth = vr.entries.filter(e => (e.date || "").startsWith(m.month));
  const goods = inMonth.filter(e => e.type === "goods").reduce((a, e) => a + n(e.amount), 0);
  const other = inMonth.filter(e => e.type !== "goods").reduce((a, e) => a + n(e.amount), 0);
  const fromSyrve = m.cost !== null && m.cost !== undefined;
  const food = fromSyrve ? n(m.cost) : goods;
  const appsCost = apps ? apps.total.cost : 0;
  // without Syrve's cost the bought goods stand in for the food, and they already contain what was written off
  const writeoff = fromSyrve && m.writeoffs ? WO_KINDS.reduce((a, k) => a + n(m.writeoffs[k]), 0) : 0;
  const run = monthDays(m.month, today), share = run ? run.day / run.days : 1, fixed = fixedTotal * share, variable = fromSyrve ? other : 0;
  const profit = n(m.income) - food - writeoff - fixed - variable - appsCost, vat = n(m.income) - n(m.income) / 1.18;
  const expected = run ? (n(m.income) - food - writeoff - appsCost) / share - variable - fixedTotal : null;
  return { food, writeoff, woFailed: fromSyrve && !m.writeoffs, fromSyrve, fixed, fixedMonth: fixedTotal, day: run ? run.day : null, days: run ? run.days : null,
    variable, hasApps: !!apps && (apps.total.sales > 0 || appsCost > 0), appsCost, appsEst: apps ? apps.total.est : 0, profit, vat, afterVat: profit - vat, expected };
}

// ====================== MAIN (overview at "/") ======================
async function renderMain(view, demo, fresh = false) {
  if (!view.dataset.loaded) view.innerHTML = demo + `<div class="loading">${esc(t("loading"))}</div>`;
  const ym = ymNow();
  // each source loads on its own, so one failing box doesn't break the page
  const [fx, vr, rt, tk, live, monthly, debts, emp, apps, sal] = await Promise.allSettled([
    loadData("fixed"), loadData("variable"), loadData("ratings"), loadData("tasks"),
    loadSyrve("live", "", fresh), loadSyrve("monthly", "", fresh), loadSyrve("debts", "", fresh),
    loadData("staff"), loadApps(fresh), loadSalaries(fresh),
  ]);
  const ok = r => r.status === "fulfilled";
  const failed = r => `<div class="value muted">—</div><div class="hint bad-text">${esc(t("load_failed"))}${r.reason ? ": " + esc(r.reason.message) : ""}</div>`;
  const link = tab => `<a class="box-link" href="/dashboard/#${tab}" title="${esc(t("open"))}">→</a>`;
  const box = (cls, label, icon, tab, body) =>
    `<section class="card box ${cls}"><div class="box-head"><span class="label">${icon} ${esc(label)}</span>${tab ? link(tab) : ""}</div>${body}</section>`;

  const salOk = ok(sal) && !sal.value.error && ok(emp);
  const F = ok(fx) ? fixedTotals(fx.value, ok(emp) ? salLinks(emp.value, ok(sal) ? sal.value : null) : null, ym) : null;
  const fxEst = F && F.est ? ` (${esc(t("fx_approx"))})` : "";
  const V = ok(vr) ? variableTotals(vr.value, ym) : null;
  const D = ok(debts) ? n(debts.value.total) : null;
  const months = ok(monthly) ? monthly.value.months : [];
  const cur = months[months.length - 1], prev = months[months.length - 2];
  const income = cur ? n(cur.income) : null;

  // 2. Fixed costs
  const fixedBox = F ? `<div class="value num">${money(F.total)}</div><div class="hint">${esc(t("per_month"))}${fxEst} · ${esc(t("unpaid"))} ${money(F.unpaid)}</div>${salOk ? "" : `<div class="hint bad-text">${esc(t("sal_failed"))}</div>`}` : failed(fx);

  // 3. Left to pay = unpaid fixed + unpaid variable + supplier debts
  let leftBox;
  if (F && V && D !== null) {
    const left = F.unpaid + V.unpaid + D;
    leftBox = `<div class="value num ${left > 0 ? "bad" : ""}">${money(left)}</div>
      <div class="hint">${esc(t("debts_short"))} ${money(D)} · ${esc(t("fixed_short"))} ${money(F.unpaid)} · ${esc(t("variable_short"))} ${money(V.unpaid)}</div>`;
  } else leftBox = failed([fx, vr, debts].find(r => !ok(r)) || {});

  // 4. Today's income
  const liveBox = ok(live)
    ? `<div class="value num">${money(live.value.total)}</div><div class="hint">${live.value.orders ? live.value.orders + " " + esc(t("orders").toLowerCase()) : esc(t("today"))}</div>`
    : failed(live);

  // 5. Monthly income
  let monthBox = failed(monthly);
  if (cur) {
    const ch = prev && prev.income ? Math.round((cur.income - prev.income) / prev.income * 100) : null;
    monthBox = `<div class="value num">${money(cur.income)}</div><div class="hint">${esc(monthLabel(cur.month))}${ch !== null ? ` · ${ch >= 0 ? "+" : "−"}${Math.abs(ch)}% ${esc(t("vs_last_month"))}` : ""}</div>`;
  }

  // 6. Rating — average of each app's latest score
  let ratingBox = failed(rt);
  if (ok(rt)) {
    const latest = PLATFORMS.map(p => rt.value.entries.filter(e => e.platform === p).sort((a, b) => (b.date || "").localeCompare(a.date || ""))[0]).filter(Boolean);
    const avg = latest.length ? latest.reduce((a, e) => a + n(e.rating), 0) / latest.length : null;
    const per = PLATFORMS.filter(p => p !== "other" || latest.some(e => e.platform === "other"))
      .map(p => { const e = latest.find(x => x.platform === p); return `${esc(t(p))} ${e ? n(e.rating).toFixed(1) : "—"}`; }).join(" · ");
    ratingBox = `<div class="value num">${avg !== null ? avg.toFixed(2) : "—"} <span class="unit">${avg !== null ? esc(t("average")) : esc(t("no_rating"))}</span></div><div class="hint">${per}</div>`;
  }

  // 7. Employees today
  let empBox = failed(emp), empCount = "";
  if (ok(emp)) { const w = whoWorksToday(emp.value); empBox = w.html; empCount = ` · ${w.count}`; }

  // 8. Daily tasks (tick here)
  let taskBox = failed(tk), taskCount = "";
  const today = todayISO();
  if (ok(tk)) {
    const daily = tk.value.daily;
    const done = daily.filter(x => x.done && x.done[today]).length;
    taskCount = ` · ${done} / ${daily.length}`;
    taskBox = daily.length ? `<div class="progress main-progress"><div style="width:${daily.length ? Math.round(done / daily.length * 100) : 0}%"></div></div>
      <ul class="task-list">${daily.map(x => { const d = !!(x.done && x.done[today]); return `<li class="task ${d ? "done" : ""}">
        <input type="checkbox" data-id="${x.id}" ${d ? "checked" : ""}><span class="title">${esc(x.title)}</span><span class="meta">${esc(x.assignee || "")}</span><span></span></li>`; }).join("")}</ul>`
      : `<div class="empty">${esc(t("no_tasks"))}</div>`;
  }

  const upd = new Date();
  view.dataset.loaded = "1";
  const DASH = "/dashboard/" + location.search + "#", GO = `<span class="go" aria-hidden="true">→</span>`;
  const tile = (tab, title, body, cls = "") => `<a class="tile press ${cls}" href="${DASH}${tab}" data-tab="${tab}"><span class="tile-h"><span class="tile-t">${esc(title)}</span>${GO}</span>${body}</a>`;
  const err = r => `<span class="fig">—</span><span class="soft bad-text">${esc(t("load_failed"))}${r && r.reason ? ": " + esc(r.reason.message) : ""}</span>`;

  // the profit so far (fixed costs by day), the expected end of the month, and the supplier debts beside them, never taken off
  let profit;
  if (income !== null && F && ok(vr)) {
    const P = monthProfit(cur, F.total, vr.value, ok(apps) ? appsMonth(apps.value, monthly.value, cur.month) : null, todayISO());
    const run = P.day !== null, days = run ? t("fx_days").replace("{d}", P.day).replace("{n}", P.days) : "";
    const steps = [[t("income"), income, "monthly", "in"], [t("food_cost"), -P.food, "menu"]];
    if (P.writeoff) steps.push([t("writeoffs"), -P.writeoff, "live"]);
    steps.push([t("tab_fixed"), -P.fixed, "fixed", "", [days, F.est ? t("fx_approx") : ""].filter(Boolean).join(", ")]);
    if (P.fromSyrve) steps.push([t("tab_variable"), -P.variable, "variable"]);
    if (P.hasApps) steps.push([t("apps_cost"), -P.appsCost, "monthly", "", P.appsEst ? t("ap_approx") : ""]);
    steps.push([S.lang === "ka" ? (P.profit < 0 ? "ზარალი" : "მოგება") : P.profit < 0 ? "Loss" : "Profit", P.profit, "monthly", P.profit < 0 ? "loss" : "plus"]);
    const top = Math.max(1, ...steps.map(x => Math.abs(x[1])));
    profit = `<div class="pl"><h2>${esc(t(run ? "profit_so_far" : "profit_month"))}</h2><span class="fig ${P.profit < 0 ? "loss" : ""}">${money(Math.round(P.profit))}</span>
        <p class="soft">${esc(t("vat_after"))}<br><b>${money(Math.round(P.afterVat))}</b> (${esc(t("vat_word"))} ${money(Math.round(P.vat))})</p>
        ${run ? `<p class="soft">${esc(t("expected_profit"))}<br><b>${money(Math.round(P.expected))}</b> (${esc(t("expected_how"))})</p>` : ""}
        <p class="soft">${esc(t("supplier_debts"))}<br>${D !== null ? `<b>${money(D)}</b> (${esc(t("debts_not_in_profit"))})` : `<span class="bad-text">${esc(t("load_failed"))}</span>`}</p>
        ${ok(apps) ? "" : `<p class="soft">${esc(t("ap_load_failed"))}</p>`}${P.woFailed ? `<p class="soft">${esc(t("wo_load_failed"))}</p>` : ""}${P.fromSyrve ? "" : `<p class="soft">${esc(t("cost_fallback"))}</p>`}
        <a class="lbtn press" href="${DASH}monthly">${esc(t("tab_monthly"))} ${GO}</a></div>
      <div class="fall" style="--n:${steps.length}">${steps.map(([label, v, tab, cls = "", note = ""], i) => `<a href="${DASH}${tab}" class="${cls}" style="--i:${i}"><span class="ft"><i style="--b:${(Math.abs(v) / top * 100).toFixed(2)}%"></i></span>
        <span class="fc"><b>${money(Math.round(v))}</b><span class="fl">${esc(label)}${note ? ` (${esc(note)})` : ""}</span></span></a>`).join("")}</div>`;
  } else profit = `<div class="pl"><h2>${esc(t("profit_month"))}</h2>${err([monthly, fx, vr].find(r => !ok(r)))}</div>`;

  const ch = cur && prev && prev.income ? Math.round((cur.income - prev.income) / prev.income * 100) : null;
  const live1 = ok(live) ? `<span class="fig">${money(live.value.total)}</span><span class="soft">${live.value.orders ? live.value.orders + " " + esc(t("orders").toLowerCase()) : esc(t("today"))}</span>` : err(live);
  const month1 = cur ? `<span class="fig">${money(cur.income)}</span><span class="soft">${esc(monthLabel(cur.month))}${ch !== null ? `<br>${ch >= 0 ? "+" : "−"}${Math.abs(ch)}% ${esc(t("vs_last_month"))}` : ""}</span>` : err(monthly);
  const fixed1 = F ? `<span class="fig">${money(F.total)}</span><span class="soft">${esc(t("per_month"))}${fxEst}<br>${esc(t("unpaid"))} ${money(F.unpaid)}</span>${salOk ? "" : `<span class="soft bad-text">${esc(t("sal_failed"))}</span>`}` : err(fx);
  const left1 = F && V && D !== null ? `<span class="fig">${money(F.unpaid + V.unpaid + D)}</span><span class="parts">${[[D, 1], [F.unpaid, 2], [V.unpaid, 3]].filter(x => x[0] > 0).map(([v, k]) => `<i class="k${k}" style="flex:${v} 1 0"></i>`).join("")}</span>
    <span class="keys"><span><i class="k1"></i>${esc(t("debts_short"))} ${money(D)}</span><span><i class="k2"></i>${esc(t("fixed_short"))} ${money(F.unpaid)}</span><span><i class="k3"></i>${esc(t("variable_short"))} ${money(V.unpaid)}</span></span>` : err([fx, vr, debts].find(r => !ok(r)));

  let rate1 = err(rt);
  if (ok(rt)) {
    const latest = PLATFORMS.map(p => [p, rt.value.entries.filter(e => e.platform === p).sort((a, b) => (b.date || "").localeCompare(a.date || ""))[0]]).filter(x => x[0] !== "other" || x[1]);
    const have = latest.filter(x => x[1]);
    rate1 = `<span class="fig">${have.length ? (have.reduce((a, x) => a + n(x[1].rating), 0) / have.length).toFixed(2) : "—"} <span class="soft">${esc(t(have.length ? "average" : "no_rating"))}</span></span>
      <span class="scores">${latest.map(([p, e]) => `<span class="score"><span>${esc(t(p))}</span><b>${e ? n(e.rating).toFixed(1) : "—"}</b></span>`).join("")}</span>`;
  }

  // who works today, drawn along the day (a shift over midnight ends at 24:00 here)
  let emp1 = err(emp);
  if (ok(emp)) {
    const byId = Object.fromEntries((emp.value.employees || []).map(e => [e.id, e])), hr = x => Number(x.slice(0, 2)) + Number(x.slice(3, 5)) / 60;
    const on = (emp.value.shifts || []).filter(x => x.day === today && byId[x.emp] && x.from && x.to).sort((a, b) => a.from.localeCompare(b.from)).map(x => ({ ...x, a: hr(x.from), b: hr(x.to) > hr(x.from) ? hr(x.to) : 24 }));
    const h0 = Math.min(9, ...on.map(x => x.a)), h1 = Math.max(22, ...on.map(x => x.b)), at = h => ((h - h0) / (h1 - h0) * 100).toFixed(1) + "%", nowH = upd.getHours() + upd.getMinutes() / 60;
    const word = x => nowH < x.a ? `${t("starts")} ${x.from}` : nowH >= x.b ? t("finished") : t("on_shift");
    emp1 = on.length ? `<span class="lanes">${on.map(x => `<span class="lane-r"><span class="lane-t"><span>${esc(byId[x.emp].name || "?")} <span class="soft">${esc(byId[x.emp].role || "")}</span></span><span>${esc(x.from)}–${esc(x.to)}</span></span>
      <span class="lane"><i style="left:${at(x.a)};width:${((x.b - x.a) / (h1 - h0) * 100).toFixed(1)}%"></i>${nowH > h0 && nowH < h1 ? `<span class="lane-now" style="left:${at(nowH)}"></span>` : ""}</span><span class="soft small">${esc(word(x))}${x.note ? " · " + esc(x.note) : ""}</span></span>`).join("")}</span>`
      : `<span class="soft">${esc(t("nobody_today"))}</span>`;
  }

  const daily = ok(tk) ? tk.value.daily : [], done = daily.filter(x => x.done && x.done[today]).length;
  view.innerHTML = demo + `<div class="main-top"><h1>${esc(t("main"))}</h1><div><span class="soft">${esc(t("updated"))} ${pad(upd.getHours())}:${pad(upd.getMinutes())}</span>
      <button class="btn ghost" id="mainRefresh" type="button">↻ <span class="wide-only">${esc(t("refresh"))}</span></button></div></div>
    <section class="profit" data-tab="monthly">${profit}</section>
    <div class="band">${tile("live", t("today_income"), live1)}${tile("monthly", t("tab_monthly"), month1)}${tile("fixed", t("tab_fixed"), fixed1)}${tile("debts", t("left_to_pay_all"), left1)}</div>
    <div class="trio">
      <section class="tile" data-tab="tasks"><span class="tile-h"><span class="tile-t">${esc(t("daily_tasks"))}</span><a class="btn ghost" href="${DASH}tasks" title="${esc(t("open"))}">${ok(tk) ? `${done} / ${daily.length}` : ""} →</a></span>
        ${!ok(tk) ? err(tk) : daily.length ? `<div class="progress"><div style="width:${Math.round(done / daily.length * 100)}%"></div></div><ul class="task-list">${daily.map(x => { const d = !!(x.done && x.done[today]); return `<li><label class="task ${d ? "done" : ""}">
          <input type="checkbox" data-id="${x.id}" ${d ? "checked" : ""}><span class="title">${esc(x.title)}</span><span class="meta">${esc(x.assignee || "")}</span></label></li>`; }).join("")}</ul>` : `<span class="soft">${esc(t("no_tasks"))}</span>`}</section>
      ${tile("employees", t("working_today"), emp1)}
      ${tile("ratings", t("avg_rating"), rate1)}
    </div>`;

  // invoices that came since the last visit: read them, then count again
  if (ok(apps) && apps.value.todo.length && !S.appsTried) readAppDocs().then(k => { if (k && S.tab === "main") return renderMain(view, demo); }).catch(() => {});
  $("#mainRefresh", view).addEventListener("click", () => renderMain(view, demo, true).catch(e => toast(e.message)));
  if (ok(tk)) $$(".task input[type=checkbox]", view).forEach(cb => cb.addEventListener("change", () => {
    const x = tk.value.daily.find(v => v.id === cb.dataset.id); if (!x) return;
    x.done = x.done || {}; if (cb.checked) x.done[today] = true; else delete x.done[today];
    saveData("tasks"); renderMain(view, demo);
  }));
  clearInterval(S.liveTimer);
  S.liveTimer = setInterval(() => { if (S.tab === "main" && !document.hidden) renderMain(view, demo, true).catch(() => {}); }, LIVE_REFRESH_MS);
}

// ====================== 1. FIXED COSTS ======================
// A fixed cost's providers (Dec 2026): who is paid for it, each with its own cost, account, paid marks and PDFs.
//   c.providers = [{ id, name, amount, iban, pid, comment, paid: { "YYYY-MM": true }, files: [{ id, name, size, at }] }]
// A category saved before providers existed becomes one provider with its amount and paid marks.
// The category's own amount / paid are kept in step (fxSync) for anything that still reads them.
function fxProviders(c) {
  if (!Array.isArray(c.providers) || !c.providers.length) {
    c.providers = [{ id: uid(), name: "", amount: n(c.amount), iban: "", pid: "", comment: "", paid: { ...(c.paid || {}) }, files: [] }];
  }
  return c.providers;
}
const fxAmount = c => fxProviders(c).reduce((a, p) => a + n(p.amount), 0);
const fxPaidAmount = (c, ym) => fxProviders(c).filter(p => p.paid && p.paid[ym]).reduce((a, p) => a + n(p.amount), 0);
const fxPaidCount = (c, ym) => fxProviders(c).filter(p => p.paid && p.paid[ym]).length;
const fxAllPaid = (c, ym) => fxPaidCount(c, ym) === fxProviders(c).length;
function fxSync(c) {
  const provs = fxProviders(c);
  c.amount = provs.reduce((a, p) => a + n(p.amount), 0);
  const months = new Set(provs.flatMap(p => Object.keys(p.paid || {})));
  c.paid = {};
  for (const m of months) if (provs.every(p => p.paid && p.paid[m])) c.paid[m] = true;
}
const fileUrl = f => `${API}/files/${encodeURIComponent(f.id)}?name=${encodeURIComponent(f.name || "file.pdf")}`;
const fileSize = b => (b >= 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB");
function deleteFiles(files) {
  if (DEMO) return;
  for (const f of files || []) fetch(`${API}/files/${encodeURIComponent(f.id)}`, { method: "DELETE", credentials: "same-origin" }).catch(() => {});
}
async function uploadPdf(file) {
  if (file.type !== "application/pdf" && !/\.pdf$/i.test(file.name)) throw new Error(t("fx_only_pdf"));
  if (file.size > 10 * 1024 * 1024) throw new Error(t("fx_too_big"));
  if (DEMO) return { id: "demo" + uid(), name: file.name, size: file.size, at: new Date().toISOString() };
  const res = await fetch(`${API}/files?name=${encodeURIComponent(file.name)}`, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/pdf" }, body: file });
  if (res.status === 401) { showLogin(); throw new Error("unauthorized"); }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error === "not_pdf" ? t("fx_only_pdf") : body.error === "too_big" ? t("fx_too_big") : (body.error || "HTTP " + res.status));
  return body;
}

async function renderFixed(view, demo) {
  const [d, staff, sal] = await Promise.all([loadData("fixed"), loadData("staff"), loadSalaries()]);
  if (S.tab !== "fixed") return;
  const links = salLinks(staff, sal);
  const ym = ymNow();
  const day = new Date().getDate();
  const cats = d.categories;
  cats.forEach(fxProviders);
  const catName = c => c.name || (c.key ? t(c.key) : "");
  const lineOf = new Map(cats.map(c => [c, fxLine(c, links, ym)]));
  const { total, paid } = fixedTotals(d, links, ym);
  const linePaid = c => { const L = lineOf.get(c); return L.auto ? L.amount - L.paid < 0.005 : fxAllPaid(c, ym); };
  const unpaid = cats.filter(c => !linePaid(c));
  const nextDue = unpaid.filter(c => c.dueDay).sort((a, b) => n(a.dueDay) - n(b.dueDay))
    .find(c => n(c.dueDay) >= day) || unpaid.filter(c => c.dueDay).sort((a, b) => n(a.dueDay) - n(b.dueDay))[0];
  S.fxOpen = S.fxOpen || new Set();

  const pill = (isPaid, late, act, cid, pid = "", partly = "") => isPaid
    ? `<button class="pill good" data-act="${act}" data-id="${cid}" data-p="${pid}">✓ ${esc(t("paid"))}</button>`
    : partly ? `<button class="pill warn" data-act="${act}" data-id="${cid}" data-p="${pid}">${esc(partly)}</button>`
    : `<button class="pill ${late ? "bad" : "neutral"}" data-act="${act}" data-id="${cid}" data-p="${pid}">${late ? "! " + esc(t("overdue")) : "○ " + esc(t("unpaid"))}</button>`;
  const pin = (c, p, f, cls = "", ph = "", type = "text") =>
    `<input class="cell-input pv-input ${cls}" type="${type}"${type === "number" ? ' step="0.01" min="0"' : ""} data-id="${c.id}" data-p="${p.id}" data-pf="${f}" value="${esc(p[f] ?? "")}" placeholder="${esc(ph)}">`;
  const filesCell = (c, p) => `<div class="fx-files">
      ${(p.files || []).map(f => `<span class="fx-file"><a href="${DEMO ? "#" : fileUrl(f)}" target="_blank" rel="noopener" title="${esc(fileSize(f.size || 0))}"> ${esc(f.name)}</a>
        <button type="button" class="icon-btn" data-act="frename" data-id="${c.id}" data-p="${p.id}" data-f="${esc(f.id)}" title="${esc(t("fx_rename"))}">✎</button>
        <button type="button" class="icon-btn" data-act="fdel" data-id="${c.id}" data-p="${p.id}" data-f="${esc(f.id)}" title="${esc(t("delete"))}">✕</button></span>`).join("")}
      <label class="btn small fx-up">${esc(t("fx_upload"))}<input type="file" accept="application/pdf,.pdf" multiple hidden data-up="${p.id}" data-id="${c.id}"></label>
    </div>`;

  const rows = cats.map(c => {
    const provs = fxProviders(c), multi = provs.length > 1, open = S.fxOpen.has(c.id), one = provs[0];
    const L = lineOf.get(c), emps = L.emps.map(x => x.e), allPaid = linePaid(c), k = fxPaidCount(c, ym);
    const late = !allPaid && c.dueDay && n(c.dueDay) < day;
    const nFiles = provs.reduce((a, p) => a + (p.files || []).length, 0);
    const nAcc = provs.filter(p => p.iban || p.pid).length;
    const main = `<tr class="${open ? "fx-open" : ""}">
      <td><input class="cell-input" data-f="name" data-id="${c.id}" value="${esc(catName(c))}">${emps.length ? `<div class="hint fx-emps">${esc(emps.map(e => e.name || "?").join(", "))}</div>` : ""}</td>
      <td>${L.auto
        ? `<button type="button" class="btn small fx-toggle" data-act="open" data-id="${c.id}" aria-expanded="${open}">${esc(t("fx_bank"))} ${emps.length} · ${esc(t("fx_typed"))} ${L.kinds.filter(x => x === "typed").length} ${open ? "▴" : "▾"}</button>`
        : multi
        ? `<button type="button" class="btn small fx-toggle" data-act="open" data-id="${c.id}" aria-expanded="${open}">${esc(t("fx_providers_n").replace("{n}", provs.length))} ${open ? "▴" : "▾"}</button>`
        : `<div class="fx-one">${pin(c, one, "name", "", t("fx_name_ph"))}<button type="button" class="icon-btn" data-act="addp" data-id="${c.id}" title="${esc(t("fx_add_provider"))}">＋</button></div>`}</td>
      <td class="r">${L.auto ? `<span class="num"><b>${money(L.amount)}</b></span>${L.est ? ` <span class="ap-approx">${esc(t("fx_approx"))}</span>` : ""}${L.typed ? `<div class="hint">${esc(t("fx_bank"))} ${money(L.bank)} + ${esc(t("fx_typed"))} ${money(L.typed)}</div>` : `<div class="hint">${esc(t("fx_bank"))}</div>`}`
        : multi ? `<span class="num"><b>${money(L.amount)}</b></span>` : pin(c, one, "amount", "amount", "", "number")}${!L.auto && emps.length && !sal.error ? `<div class="hint">${esc(t("fx_no_salary"))}</div>` : ""}</td>
      <td><input class="cell-input day" type="number" min="1" max="31" data-f="dueDay" data-id="${c.id}" value="${esc(c.dueDay)}" placeholder="—"></td>
      <td>${L.auto ? `<span class="pill ${allPaid ? "good" : L.paid ? "warn" : "neutral"}">${allPaid ? "✓ " + esc(t("paid")) : `${money(L.paid)} / ${money(L.amount)}`}</span>`
        : multi ? pill(allPaid, late, "toggle", c.id, "", k ? t("fx_partly").replace("{k}", k).replace("{n}", provs.length) : "") : pill(allPaid, late, "ptoggle", c.id, one.id)}</td>
      <td>${L.auto
        ? `<button type="button" class="link-btn small" data-act="open" data-id="${c.id}"> ${nFiles ? nFiles + " " + esc(t("fx_files")) : esc(t("fx_files"))}</button>`
        : multi
        ? `<button type="button" class="link-btn small" data-act="open" data-id="${c.id}">${esc(t("fx_acc_n").replace("{k}", nAcc).replace("{n}", provs.length))}${nFiles ? " ·  " + nFiles : ""}</button>`
        : `<div class="fx-acc">${pin(c, one, "iban", "fx-iban", t("fx_iban"))}${pin(c, one, "pid", "fx-pid", t("fx_pid"))}</div>
           <button type="button" class="link-btn small" data-act="open" data-id="${c.id}"> ${nFiles ? nFiles + " " + esc(t("fx_files")) : esc(t("fx_files"))}</button>`}</td>
      <td><input class="cell-input" data-f="comment" data-id="${c.id}" value="${esc(c.comment)}" placeholder="…"></td>
      <td class="r"><button class="icon-btn" title="${esc(t("delete"))}" data-act="del" data-id="${c.id}">✕</button></td>
    </tr>`;
    if (!open) return main;
    const bankRow = x => `<tr class="fx-bank">
        <td><b>${esc(x.e.name || "?")}</b>${x.e.role ? ` <span class="muted small">${esc(x.e.role)}</span>` : ""}</td>
        <td class="r num"><b>${money(x.amount)}</b>${x.amount > x.paid ? ` <span class="ap-approx">${esc(t("fx_approx"))}</span>` : ""}</td>
        <td class="num small">${esc(x.e.iban || "—")}</td><td class="num small">${esc(x.e.pid || "—")}</td>
        <td>${x.amount > x.paid ? `<span class="pill warn">${money(x.paid)} / ${money(x.amount)}</span>` : x.paid ? `<span class="pill good">✓ ${esc(t("paid"))}</span>` : `<span class="muted">—</span>`}</td>
        <td class="muted small">${esc(t("fx_bank"))}</td><td></td><td></td></tr>`;
    // in a line with bank salaries: why a typed row isn't counted
    const why = (p, i) => !L.auto || L.kinds[i] === "typed" ? "" : t(L.kinds[i] === "bank" ? "fx_in_bank" : n(p.amount) ? "fx_old" : "fx_need_name");
    const prow = (p, i) => `<tr class="${why(p, i) ? "fx-off" : ""}">
        <td>${pin(c, p, "name", "", t("fx_name_ph"))}${why(p, i) ? `<div class="hint">${esc(why(p, i))}</div>` : ""}</td>
        <td class="r">${pin(c, p, "amount", "amount", "", "number")}</td>
        <td>${pin(c, p, "iban", "fx-iban", t("fx_iban"))}</td>
        <td>${pin(c, p, "pid", "fx-pid", t("fx_pid"))}</td>
        <td>${why(p, i) ? `<span class="muted">—</span>` : pill(!!(p.paid && p.paid[ym]), late, "ptoggle", c.id, p.id)}</td>
        <td>${pin(c, p, "comment", "", "…")}</td>
        <td>${filesCell(c, p)}</td>
        <td class="r">${provs.length > 1 ? `<button class="icon-btn" title="${esc(t("delete"))}" data-act="pdel" data-id="${c.id}" data-p="${p.id}">✕</button>` : ""}</td>
      </tr>`;
    return main + `<tr class="sub fx-sub"><td colspan="8">
      <table class="edit fx-prov"><thead><tr><th>${esc(t("fx_provider"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("fx_iban"))}</th><th>${esc(t("fx_pid"))}</th>
        <th>${esc(t("status"))} · ${esc(monthLabel(ym))}</th><th>${esc(t("comment"))}</th><th>${esc(t("fx_files"))}</th><th></th></tr></thead>
        <tbody>${L.auto ? L.emps.map(bankRow).join("") : ""}${provs.map(prow).join("")}</tbody>
        <tfoot><tr><td><button type="button" class="btn small" data-act="addp" data-id="${c.id}">${esc(t("fx_add_provider"))}</button></td>
          <td class="r num"><b>${money(L.amount)}</b></td><td colspan="6"></td></tr></tfoot></table>
    </td></tr>`;
  }).join("");

  view.innerHTML = demo + head(t("tab_fixed"), t("fixed_sub"), `<button class="btn" id="fxExport" data-assist="dashboard.fixed.export">${esc(t("export"))}</button>`) +
    `<div class="cards">
      ${card(t("total") + " · " + t("per_month"), money(total), [...lineOf.values()].some(L => L.est) ? esc(t("fx_approx")) : "", "hero")}
      ${card(t("paid_this_month"), money(paid), monthLabel(ym), "good")}
      ${card(t("left_to_pay"), money(total - paid), `${unpaid.length} ${esc(t("category").toLowerCase())}`, total - paid > 0 ? "bad" : "")}
      ${card(t("next_due"), nextDue ? esc(catName(nextDue)) : t("none"), nextDue ? `${esc(t("day"))} ${esc(nextDue.dueDay)} · ${money(lineOf.get(nextDue).amount - lineOf.get(nextDue).paid)}` : "")}
    </div>
    ${sal.error ? `<div class="notice bad">${esc(t("sal_failed"))}</div>` : ""}
    <div class="panel">
      <div class="table-wrap"><table class="edit fx-table">
        <thead><tr><th>${esc(t("category"))}</th><th>${esc(t("fx_provider"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("due_day"))}</th><th>${esc(t("status"))} · ${esc(monthLabel(ym))}</th><th>${esc(t("fx_account"))}</th><th>${esc(t("comment"))}</th><th></th></tr></thead>
        <tbody>${rows || `<tr><td colspan="8" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        <tfoot><tr><td>${esc(t("total"))}</td><td></td><td class="r num">${money(total)}</td><td colspan="5"></td></tr></tfoot>
      </table></div>
      <form class="form-row" id="fxAdd" data-assist="dashboard.fixed.add">
        <label class="w-l">${esc(t("name"))}<input type="text" name="name" required></label>
        <label class="w-m">${esc(t("fx_provider"))}<input type="text" name="provider"></label>
        <label class="w-s">${esc(t("amount"))}<input type="number" name="amount" step="0.01" min="0" required></label>
        <label class="w-s">${esc(t("due_day"))}<input type="number" name="dueDay" min="1" max="31"></label>
        <label>${esc(t("comment"))}<input type="text" name="comment"></label>
        <button class="btn primary" type="submit">${esc(t("add_category"))}</button>
      </form>
    </div>`;

  const find = id => cats.find(c => c.id === id);
  const prov = (c, pid) => fxProviders(c).find(p => p.id === pid);
  const done = c => { if (c) fxSync(c); saveData("fixed"); renderFixed(view, demo); };
  $$(".cell-input:not(.pv-input)", view).forEach(inp => inp.addEventListener("change", () => {
    const c = find(inp.dataset.id); if (!c) return;
    const f = inp.dataset.f;
    if (f === "name") c.name = (c.key && inp.value.trim() === t(c.key)) ? "" : inp.value.trim();
    else if (f === "dueDay") c.dueDay = inp.value ? Math.min(31, Math.max(1, n(inp.value))) : "";
    else c[f] = inp.value;
    done(c);
  }));
  $$(".pv-input", view).forEach(inp => inp.addEventListener("change", () => {
    const c = find(inp.dataset.id), p = c && prov(c, inp.dataset.p); if (!p) return;
    const f = inp.dataset.pf;
    p[f] = f === "amount" ? n(inp.value) : f === "iban" ? inp.value.trim().toUpperCase().replace(/\s+/g, "") : inp.value.trim();
    done(c);
  }));
  $$("[data-act]", view).forEach(b => b.addEventListener("click", e => {
    const c = find(b.dataset.id); if (!c) return;
    const act = b.dataset.act, p = b.dataset.p ? prov(c, b.dataset.p) : null;
    if (act === "open") { if (S.fxOpen.has(c.id)) S.fxOpen.delete(c.id); else S.fxOpen.add(c.id); return renderFixed(view, demo); }
    if (act === "toggle") { const all = fxAllPaid(c, ym); for (const x of fxProviders(c)) { x.paid = x.paid || {}; if (all) delete x.paid[ym]; else x.paid[ym] = true; } }
    if (act === "ptoggle" && p) { p.paid = p.paid || {}; if (p.paid[ym]) delete p.paid[ym]; else p.paid[ym] = true; }
    if (act === "addp") { fxProviders(c).push({ id: uid(), name: "", amount: 0, iban: "", pid: "", comment: "", paid: {}, files: [] }); S.fxOpen.add(c.id); }
    if (act === "pdel" && p) { if (!confirmDel()) return; deleteFiles(p.files); c.providers = fxProviders(c).filter(x => x !== p); }
    if (act === "del") { if (!confirmDel()) return; fxProviders(c).forEach(x => deleteFiles(x.files)); d.categories = cats.filter(x => x.id !== c.id); return done(null); }
    if ((act === "frename" || act === "fdel") && p) {
      const f = (p.files || []).find(x => x.id === b.dataset.f); if (!f) return;
      if (act === "frename") { const name = prompt(t("fx_rename"), f.name); if (!name || !name.trim()) return; f.name = name.trim().slice(0, 120); }
      else { if (!confirmDel()) return; deleteFiles([f]); p.files = p.files.filter(x => x !== f); }
    }
    done(c);
  }));
  $$("[data-up]", view).forEach(inp => inp.addEventListener("change", async () => {
    const c = find(inp.dataset.id), p = c && prov(c, inp.dataset.up); if (!p) return;
    const files = [...inp.files];
    if (!files.length) return;
    toast(t("fx_uploading"));
    let added = 0;
    for (const f of files) {
      try { const r = await uploadPdf(f); (p.files = p.files || []).push({ id: r.id, name: r.name || f.name, size: r.size || f.size, at: r.at || "" }); added++; }
      catch (err) { toast(f.name + ": " + err.message); }
    }
    if (added) done(c);
  }));
  $("#fxAdd", view).addEventListener("submit", e => {
    e.preventDefault();
    const f = new FormData(e.target);
    const amount = n(f.get("amount"));
    const c = { id: uid(), key: null, name: f.get("name").trim(), amount, dueDay: f.get("dueDay") ? n(f.get("dueDay")) : "", comment: f.get("comment") || "", paid: {}, items: [],
      providers: [{ id: uid(), name: (f.get("provider") || "").trim(), amount, iban: "", pid: "", comment: "", paid: {}, files: [] }] };
    d.categories.push(c);
    done(c);
  });
  $("#fxExport", view).addEventListener("click", () => {
    const rows = [[t("category"), t("fx_provider"), t("amount"), t("fx_iban"), t("fx_pid"), t("due_day"), t("status") + " " + monthLabel(ym), t("comment"), t("fx_files")]];
    const typedRow = (c, p) => [catName(c), p.name || "", n(p.amount), p.iban || "", p.pid || "", c.dueDay || "",
      p.paid && p.paid[ym] ? t("paid") : t("unpaid"), [c.comment, p.comment].filter(Boolean).join(" · "), (p.files || []).map(f => f.name).join("; ")];
    cats.forEach(c => {
      const L = lineOf.get(c);
      if (L.auto) L.emps.forEach(x => rows.push([catName(c), x.e.name || "?", x.amount, x.e.iban || "", x.e.pid || "", c.dueDay || "", x.amount > x.paid ? t("fx_approx") : t("paid"), t("fx_bank"), ""]));
      const counts = fxProviders(c).filter((p, i) => !L.counts || L.counts[i]);
      counts.forEach(p => rows.push(typedRow(c, p)));
    });
    rows.push([t("total"), "", total, "", "", "", "", "", ""]);
    exportXlsx(`fixed-costs-${ym}.xlsx`, t("tab_fixed"), rows);
  });
}

// ====================== 2. VARIABLE COSTS ======================
async function renderVariable(view, demo) {
  const d = await loadData("variable");
  const ym = S.varMonth;
  const list = d.entries.filter(e => (e.date || "").startsWith(ym)).sort((a, b) => (b.date || "").localeCompare(a.date || ""));
  const total = list.reduce((a, e) => a + n(e.amount), 0);
  const byType = Object.fromEntries(VAR_TYPES.map(k => [k, list.filter(e => e.type === k).reduce((a, e) => a + n(e.amount), 0)]));
  const unpaidMonth = list.filter(e => !e.paid).reduce((a, e) => a + n(e.amount), 0);

  const typeSelect = (val, attrs) => `<select ${attrs}>${VAR_TYPES.map(k => `<option value="${k}" ${k === val ? "selected" : ""}>${esc(t(k))}</option>`).join("")}</select>`;
  const rows = list.map(e => `<tr>
    <td><input class="cell-input" type="date" data-f="date" data-id="${e.id}" value="${esc(e.date)}"></td>
    <td>${typeSelect(e.type, `class="cell-input" data-f="type" data-id="${e.id}"`)}</td>
    <td><input class="cell-input" data-f="name" data-id="${e.id}" value="${esc(e.name)}"></td>
    <td class="r"><input class="cell-input amount" type="number" step="0.01" min="0" data-f="amount" data-id="${e.id}" value="${esc(e.amount)}"></td>
    <td>${e.paid
      ? `<button class="pill good" data-act="paid" data-id="${e.id}">✓ ${esc(t("paid"))}</button>`
      : `<button class="pill neutral" data-act="paid" data-id="${e.id}">○ ${esc(t("unpaid"))}</button>`}</td>
    <td><input class="cell-input" data-f="comment" data-id="${e.id}" value="${esc(e.comment)}" placeholder="…"></td>
    <td class="r"><button class="icon-btn" data-act="del" data-id="${e.id}" title="${esc(t("delete"))}">✕</button></td>
  </tr>`).join("");

  const defaultDate = ym === ymNow() ? todayISO() : ym + "-01";
  view.innerHTML = demo + head(t("tab_variable"), t("var_sub"),
    `<input type="month" id="varMonth" value="${ym}"><button class="btn" id="varExport" data-assist="dashboard.variable.export">${esc(t("export"))}</button>`) +
    `<div class="cards">
      ${card(t("month_total"), money(total), esc(monthLabel(ym)), "hero")}
      ${card(t("unpaid_total"), money(unpaidMonth), esc(monthLabel(ym)), unpaidMonth > 0 ? "bad" : "")}
      ${VAR_TYPES.map(k => card(t(k), money(byType[k]))).join("")}
    </div>
    <div class="panel">
      <div class="table-wrap"><table class="edit">
        <thead><tr><th>${esc(t("date"))}</th><th>${esc(t("type"))}</th><th>${esc(t("name"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("status"))}</th><th>${esc(t("comment"))}</th><th></th></tr></thead>
        <tbody>${rows || `<tr><td colspan="7" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        ${list.length ? `<tfoot><tr><td colspan="3">${esc(t("total"))}</td><td class="r num">${money(total)}</td><td colspan="3"></td></tr></tfoot>` : ""}
      </table></div>
      <form class="form-row" id="varAdd" data-assist="dashboard.variable.add">
        <label class="w-s">${esc(t("date"))}<input type="date" name="date" value="${defaultDate}" required></label>
        <label class="w-s">${esc(t("type"))}${typeSelect("goods", 'name="type"')}</label>
        <label class="w-l">${esc(t("name"))}<input type="text" name="name" required></label>
        <label class="w-s">${esc(t("amount"))}<input type="number" name="amount" step="0.01" min="0" required></label>
        <label>${esc(t("comment"))}<input type="text" name="comment"></label>
        <button class="btn primary" type="submit">${esc(t("add"))}</button>
      </form>
    </div>`;

  $("#varMonth", view).addEventListener("change", e => { S.varMonth = e.target.value || ymNow(); renderVariable(view, demo); });
  const find = id => d.entries.find(x => x.id === id);
  $$(".cell-input", view).forEach(inp => inp.addEventListener("change", () => {
    const e = find(inp.dataset.id); if (!e) return;
    e[inp.dataset.f] = inp.dataset.f === "amount" ? n(inp.value) : inp.value;
    saveData("variable"); renderVariable(view, demo);
  }));
  $$("[data-act=del]", view).forEach(b => b.addEventListener("click", () => {
    if (!confirmDel()) return;
    d.entries = d.entries.filter(x => x.id !== b.dataset.id); saveData("variable"); renderVariable(view, demo);
  }));
  $$("[data-act=paid]", view).forEach(b => b.addEventListener("click", () => {
    const e = find(b.dataset.id); if (!e) return;
    e.paid = !e.paid; saveData("variable"); renderVariable(view, demo);
  }));
  $("#varAdd", view).addEventListener("submit", ev => {
    ev.preventDefault();
    const f = new FormData(ev.target);
    d.entries.push({ id: uid(), date: f.get("date"), type: f.get("type"), name: f.get("name").trim(), amount: n(f.get("amount")), comment: f.get("comment") || "", paid: false });
    S.varMonth = String(f.get("date")).slice(0, 7);
    saveData("variable"); renderVariable(view, demo);
  });
  $("#varExport", view).addEventListener("click", () => {
    const rows = [[t("date"), t("type"), t("name"), t("amount"), t("status"), t("comment")]];
    list.forEach(e => rows.push([e.date, t(e.type), e.name, n(e.amount), e.paid ? t("paid") : t("unpaid"), e.comment || ""]));
    rows.push([t("total"), "", "", total, "", ""]);
    exportXlsx(`variable-costs-${ym}.xlsx`, t("tab_variable"), rows);
  });
}

// ====================== 3. LIVE INCOME ======================
// One day or a range of days. Today (the default) refreshes itself; any other range is fixed.
// Clicking a payment type opens every payment of that type: customer, products, and for B2B
// customers whether we issued them a waybill on rs.ge.
const isoDay = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const shiftDay = (day, k) => { const d = new Date(day + "T12:00:00"); d.setDate(d.getDate() + k); return isoDay(d); };
const dm = day => `${day.slice(8, 10)}.${day.slice(5, 7)}`;
const dmy = day => `${dm(day)}.${day.slice(0, 4)}`;
// date ranges per tab ("live", "menu"); today by default
function rangeOf(key) { const today = todayISO(), r = (S.ranges || {})[key]; return r && r.to <= today ? r : { from: today, to: today }; }
function liveRange() { return rangeOf("live"); }
const rangeQuery = r => `?from=${r.from}&to=${r.to}`;
const rangeLabel = r => (r.from === r.to ? dmy(r.from) : `${dmy(r.from)} – ${dmy(r.to)}`);

function calendarHtml(key) {
  const r = rangeOf(key), today = todayISO();
  const ym = S.calMonth || r.to.slice(0, 7);
  const [y, m] = ym.split("-").map(Number);
  const first = new Date(y, m - 1, 1);
  const start = shiftDay(isoDay(first), -((first.getDay() + 6) % 7)); // back to Monday
  const pick = S.calPick; // first click of a new range
  const lo = pick || r.from, hi = pick || r.to;
  let cells = "";
  for (let i = 0; i < 42; i++) {
    const day = shiftDay(start, i);
    const cls = ["rc-day",
      day.slice(0, 7) !== ym ? "out" : "",
      day >= lo && day <= hi ? "in" : "", day === lo ? "lo" : "", day === hi ? "hi" : "",
      day === today ? "today" : ""].filter(Boolean).join(" ");
    cells += `<button type="button" class="${cls}" data-day="${day}" ${day > today ? "disabled" : ""}>${Number(day.slice(8))}</button>`;
  }
  const quick = [["pick_today", "today"], ["pick_yesterday", "yesterday"], ["pick_week", "week"], ["pick_month", "month"], ["pick_last_month", "lastmonth"], ["pick_6m", "6m"], ["pick_12m", "12m"]];
  return `<div class="rc-head"><button type="button" class="btn small" data-cal="-1">‹</button>
      <b>${esc(monthLabel(ym))}</b><button type="button" class="btn small" data-cal="1" ${ym >= today.slice(0, 7) ? "disabled" : ""}>›</button></div>
    <div class="rc-grid">${t("wdays").map(w => `<span class="rc-wd">${esc(w)}</span>`).join("")}${cells}</div>
    ${pick ? `<div class="muted small rc-note">${esc(t("pick_end"))}</div>` : ""}
    <div class="rc-quick">${quick.map(([k, v]) => `<button type="button" class="btn small" data-quick="${v}">${esc(t(k))}</button>`).join("")}</div>`;
}

function quickRange(kind) {
  const today = todayISO();
  if (kind === "yesterday") { const y = shiftDay(today, -1); return { from: y, to: y }; }
  if (kind === "week") { const d = new Date(today + "T12:00:00"); return { from: shiftDay(today, -((d.getDay() + 6) % 7)), to: today }; }
  if (kind === "month") return { from: today.slice(0, 8) + "01", to: today };
  if (kind === "lastmonth") { const ym = ymShift(today.slice(0, 7), -1); return { from: ym + "-01", to: shiftDay(today.slice(0, 8) + "01", -1) }; }
  if (kind === "6m" || kind === "12m") return { from: ymShift(today.slice(0, 7), kind === "6m" ? -5 : -11) + "-01", to: today }; // this month included
  return { from: today, to: today };
}

function wireCalendar(view, key, onChange) {
  const pop = $("#calPop", view);
  const setRange = r => { S.ranges = { ...S.ranges, [key]: r }; S.calPick = null; S.calMonth = null; onChange(); };
  $("#rangeBtn", view).addEventListener("click", e => { e.stopPropagation(); pop.hidden = !pop.hidden; if (!pop.hidden) { pop.innerHTML = calendarHtml(key); } });
  pop.addEventListener("click", e => {
    e.stopPropagation();
    const b = e.target.closest("button"); if (!b || b.disabled) return;
    if (b.dataset.cal) { S.calMonth = ymShift(S.calMonth || rangeOf(key).to.slice(0, 7), Number(b.dataset.cal)); pop.innerHTML = calendarHtml(key); return; }
    if (b.dataset.quick) return setRange(quickRange(b.dataset.quick));
    const day = b.dataset.day; if (!day) return;
    if (!S.calPick) { S.calPick = day; pop.innerHTML = calendarHtml(key); return; }
    setRange({ from: [S.calPick, day].sort()[0], to: [S.calPick, day].sort()[1] });
  });
  if (!S.calBound) { // once: a click anywhere else closes the calendar
    S.calBound = true;
    document.addEventListener("click", () => {
      const p = $("#calPop");
      if (p && !p.hidden) { p.hidden = true; S.calPick = null; S.calMonth = null; }
    });
  }
}

function payName(s) {
  const k = String(s || "").toLowerCase();
  if (/cash|нал|ნაღდ/.test(k)) return t("cash");
  if (/card|карт|ბარათ|visa|master/.test(k)) return t("card");
  if (/credit|кредит/.test(k)) return t("credit");
  return s;
}

async function renderLive(view, demo, fresh = false) {
  const range = liveRange();
  const isToday = range.from === todayISO() && range.to === range.from;
  const q = rangeQuery(range);
  if (!S.syrve["live" + q]) view.innerHTML = demo + `<div class="loading">${esc(t("loading"))}</div>`;
  const r = await loadSyrve("live", q, fresh);
  const maxPay = Math.max(1, ...r.byPayType.map(p => p.sum));
  // sales first (largest first), then marketing, then the write-off reasons in Syrve's order
  const KIND_RANK = { marketing: 1, writeoff: 2 };
  const payRows = r.byPayType.map((p, i) => ({ ...p, i })).sort((a, b) => ((KIND_RANK[a.kind] || 0) - (KIND_RANK[b.kind] || 0)) || (a.kind === "writeoff" ? a.i - b.i : b.sum - a.sum));
  // this tab's income: sales + marketing (menu price) + write-offs (cost); the average check stays on sales
  const income = r.income ?? r.total;
  const splitLine = r.income !== undefined ? t("split_line").replace("{a}", money(r.total)).replace("{b}", money(r.marketing || 0)).replace("{c}", money(r.writeoff || 0)) : "";
  const avg = r.orders ? r.total / r.orders : 0;
  // income per hour (divided by `days` for a range's average day), first hour sold to last
  const hourPoints = (days = 1) => {
    const pts = [];
    if (!r.byHour || !r.byHour.length) return pts;
    const lo = Math.min(...r.byHour.map(h => h.hour)), hi = Math.max(...r.byHour.map(h => h.hour));
    for (let h = lo; h <= hi; h++) {
      const x = r.byHour.find(x => x.hour === h) || {};
      const v = (x.income ?? x.sum ?? 0) / days;
      pts.push({ hour: h, label: pad(h) + ":00", value: v, tip: `${pad(h)}:00–${pad(h + 1)}:00: ${money(v)}` });
    }
    return pts;
  };
  let chart = [], chartTitle = t("by_hour"), hourAvg = [];
  if (range.from === range.to) {
    chart = hourPoints();
    // today's hour still in progress isn't ranked
    markPeaks(chart, isToday ? chart.findIndex(p => p.hour === new Date().getHours()) : -1);
  } else {
    chartTitle = t("by_day");
    for (let d = range.from; d <= range.to; d = shiftDay(d, 1)) {
      const x = (r.byDay || []).find(x => x.day === d) || {};
      const v = x.income ?? x.sum ?? 0;
      chart.push({ label: dm(d), value: v, tip: `${dmy(d)}: ${money(v)}` });
    }
    if (r.salesDays) hourAvg = markPeaks(hourPoints(r.salesDays));
  }
  // average order (income without marketing ÷ orders without marketing) per day and per hour
  const avgPoint = (label, tipLabel, x) => {
    const o = x ? n(x.orders) : 0, net = x ? n(x.net) : 0, v = o ? net / o : 0;
    return { label, value: v, empty: !o,
      tip: `${tipLabel}: ${o ? money(v) : t("none")} · ${t("orders_n").replace("{n}", o)} · ${money(net)}` };
  };
  const hasAvg = list => (list || []).some(x => x.orders !== undefined);
  let avgDay = [], avgHour = [];
  if (range.from !== range.to && hasAvg(r.byDay)) {
    for (let d = range.from; d <= range.to; d = shiftDay(d, 1)) avgDay.push(avgPoint(dm(d), dmy(d), (r.byDay || []).find(x => x.day === d)));
  }
  if (hasAvg(r.byHour)) {
    const lo = Math.min(...r.byHour.map(h => h.hour)), hi = Math.max(...r.byHour.map(h => h.hour));
    for (let h = lo; h <= hi; h++) avgHour.push({ hour: h, ...avgPoint(pad(h) + ":00", `${pad(h)}:00–${pad(h + 1)}:00`, r.byHour.find(x => x.hour === h)) });
    // today's hour still in progress isn't ranked; hours without orders aren't either
    markPeaks(avgHour, isToday ? avgHour.findIndex(p => p.hour === new Date().getHours()) : -1, true);
  }
  // average per weekday (Mon … Sun) over the range: this tab's income (like the day chart) ÷ that weekday's
  // days with sales; today's day isn't finished, so it's left out. Orders / check use real sales.
  let weekPts = [];
  if (range.from !== range.to) {
    const W = Array.from({ length: 7 }, () => ({ income: 0, days: 0, orders: 0, net: 0 }));
    const wdOf = d => (new Date(d + "T12:00:00Z").getUTCDay() + 6) % 7; // Monday = 0
    for (const x of r.byDay || []) {
      if (x.day < range.from || x.day > range.to || x.day === todayISO() || !(n(x.sum) > 0)) continue;
      const w = W[wdOf(x.day)];
      w.income += n(x.income ?? x.sum); w.days++; w.orders += n(x.orders); w.net += n(x.net ?? x.sum);
    }
    // all seven weekdays are always shown; one without sales days in the range stays empty and unranked
    weekPts = [0, 1, 2, 3, 4, 5, 6].map(i => {
      const w = W[i], v = w.days ? w.income / w.days : 0;
      if (!w.days) return { label: t("wdays")[i], value: 0, empty: true, tip: t("wd_none").replace("{d}", t("wdays_full")[i]) };
      const tip = t("wd_tip").replace("{d}", t("wdays_full")[i]).replace("{v}", money(v)).replace("{n}", w.days)
        .replace("{o}", w.days ? Math.round(w.orders / w.days) : 0).replace("{c}", w.orders ? money(w.net / w.orders) : t("none"));
      return { label: t("wdays")[i], value: v, empty: !w.days, tip };
    });
    markPeaks(weekPts, -1, true);
  }
  const avgPanel = (title, sub, pts, legend) => `<div class="panel"><div class="panel-head"><h3>${esc(title)}</h3><span class="muted small">${esc(sub)}</span></div><div class="panel-body">
        ${pts.some(p => !p.empty) ? barChart(pts, { height: 200, width: panelWidth(true) }) + (legend ? peakLegend() : "") : `<div class="empty">${esc(t("no_entries"))}</div>`}
      </div></div>`;
  const upd = new Date(r._at || Date.now());
  if (S.livePay && !r.byPayType.some(p => p.name === S.livePay)) S.livePay = null;

  view.innerHTML = demo + head(t("tab_live"), isToday ? t("live_sub") : t("range_sub"),
    `<div class="range-pick"><button class="btn range-btn" id="rangeBtn" data-assist="dashboard.live.dates" type="button"> ${esc(rangeLabel(range))}</button><div class="rc-pop panel" id="calPop" hidden></div></div>
     <span class="muted small">${esc(t("updated"))} ${pad(upd.getHours())}:${pad(upd.getMinutes())}</span><button class="btn" id="liveRefresh" data-assist="dashboard.live.refresh">${esc(t("refresh"))}</button>`) +
    `<div class="cards">
      ${card(isToday ? t("today_income") : t("income_range"), money(income), esc(rangeLabel(range)) + (splitLine ? `<div class="split-line">${esc(splitLine)}</div>` : ""), "hero")}
      ${card(t("orders"), r.orders ? String(r.orders) : t("none"))}
      ${card(t("avg_check"), r.orders ? money(avg) : t("none"))}
    </div>
    <div class="grid-2">
      <div class="panel"><div class="panel-head"><h3>${esc(t("by_payment"))}</h3>${r.byPayType.length && r.source !== "cashshifts" ? `<span class="muted small">${esc(t("pay_click"))}</span>` : ""}</div><div class="panel-body">
        ${payRows.length ? `<div class="split">${payRows.map(p => `
          <button type="button" class="split-row pay-row ${p.kind ? "pay-" + p.kind : ""} ${S.livePay === p.name ? "on" : ""}" data-pay="${esc(p.name)}" data-wo="${esc(p.wo || "")}" ${r.source === "cashshifts" ? "disabled" : ""}>
          <span>${esc(payName(p.name))} <span class="chev">›</span>${p.kind === "marketing" ? `<div class="muted small">${esc(t("at_menu_price"))}</div>` : p.kind === "writeoff" ? `<div class="muted small">${esc(t("wo_note").replace("{n}", p.acts || 0))}</div>` : ""}</span>
          <span class="num"><b>${money(p.sum)}</b> <span class="muted small">${income ? Math.round(p.sum / income * 100) : 0}%</span></span>
          <div class="bar-track"><div class="bar-fill" style="width:${(p.sum / maxPay * 100).toFixed(1)}%"></div></div></button>`).join("")}</div>`
        : `<div class="empty">${esc(t("no_entries"))}</div>`}
      </div></div>
      <div><div class="panel"><div class="panel-head"><h3>${esc(chartTitle)}</h3></div><div class="panel-body">
        ${chart.length ? barChart(chart, { height: 200, width: panelWidth(true) }) + (range.from === range.to ? peakLegend() : "") : `<div class="empty">${esc(t("no_entries"))}</div>`}
      </div></div>
      ${weekPts.length ? `<div class="panel"><div class="panel-head"><h3>${esc(t("by_weekday"))}</h3><span class="muted small">${esc(t("wd_sub"))}</span></div><div class="panel-body">
        ${weekPts.some(p => !p.empty) ? barChart(weekPts, { height: 200, width: panelWidth(true) }) + peakLegend() : `<div class="empty">${esc(t("no_entries"))}</div>`}
      </div></div>` : ""}
      ${range.from !== range.to ? `<div class="panel"><div class="panel-head"><h3>${esc(t("by_hour_avg"))}</h3>${r.salesDays ? `<span class="muted small">${esc(t("days_with_sales").replace("{n}", r.salesDays))}</span>` : ""}</div><div class="panel-body">
        ${hourAvg.length ? barChart(hourAvg, { height: 200, width: panelWidth(true) }) + peakLegend() : `<div class="empty">${esc(t("no_entries"))}</div>`}
      </div></div>` : ""}
      ${avgDay.length ? avgPanel(t("avg_by_day"), t("avg_no_marketing"), avgDay, false) : ""}
      ${avgHour.length ? avgPanel(t("avg_by_hour"), range.from !== range.to ? t("avg_all_days") : t("avg_no_marketing"), avgHour, true) : ""}</div>
    </div>
    ${r.writeoffError ? `<div class="notice" style="margin-top:12px">${esc(t("wo_error"))}: ${esc(r.writeoffError)}</div>` : ""}
    <div id="payDetail"></div>`;
  wireChartHover(view);
  wireCalendar(view, "live", () => { S.livePay = null; renderLive(view, demo).catch(e => toast(e.message)); });
  $("#liveRefresh", view).addEventListener("click", () => renderLive(view, demo, true).catch(e => toast(e.message)));
  $$(".pay-row", view).forEach(b => b.addEventListener("click", () => {
    S.livePay = S.livePay === b.dataset.pay ? null : b.dataset.pay;
    S.livePayWo = S.livePay ? b.dataset.wo || "" : "";
    $$(".pay-row", view).forEach(x => x.classList.toggle("on", x.dataset.pay === S.livePay));
    renderPayDetail(view, range, fresh);
  }));
  if (S.livePay) renderPayDetail(view, range, fresh);
  clearInterval(S.liveTimer);
  if (range.to === todayISO()) S.liveTimer = setInterval(() => { if (S.tab === "live" && !document.hidden && !S.calPick && $("#calPop")?.hidden !== false) renderLive(view, demo, true).catch(() => {}); }, LIVE_REFRESH_MS);
}

// B2B: only the orders and whether we uploaded a waybill for each on rs.ge.
function renderB2B(box, view, d, range) {
  const multiDay = range.from !== range.to;
  const status = o => {
    if (d.waybillError || !o.customer) return "";
    return o.waybill ? t("wb_uploaded") + " · № " + o.waybill.number : t("wb_not_uploaded");
  };
  const cell = o => {
    if (d.waybillError || !o.customer) return `<span class="muted">—</span>`;
    return o.waybill ? `<span class="pill good">✓ ${esc(t("wb_uploaded"))}</span> <span class="muted small num">№ ${esc(o.waybill.number)}</span>`
      : `<span class="pill bad">✗ ${esc(t("wb_not_uploaded"))}</span>`;
  };
  const withWb = d.orders.filter(o => o.waybill).length;
  box.innerHTML = `<div class="panel pay-detail">
    <div class="panel-head"><h3>${esc(d.name)} · ${esc(rangeLabel(range))}</h3>
      <div class="actions"><span class="num"><b>${money(d.total)}</b> · ${esc(t("wb_of").replace("{a}", withWb).replace("{b}", d.orders.length))}</span>
      <button class="btn small" id="payExport">${esc(t("export"))}</button><button class="btn small ghost" id="payClose">✕ ${esc(t("close"))}</button></div></div>
    ${d.waybillError ? `<div class="notice bad" style="margin:12px 16px 0">rs.ge: ${esc(d.waybillError)}</div>` : ""}
    <div class="table-wrap"><table>
      <thead><tr><th>${esc(multiDay ? t("date") : t("time"))}</th><th>${esc(t("order_no"))}</th><th>${esc(t("customer"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("waybill"))}</th></tr></thead>
      <tbody>${d.orders.length ? d.orders.map(o => `<tr>
        <td class="nowrap num">${multiDay ? esc(dm(o.day)) + " " : ""}${esc(o.time)}</td><td class="num">${esc(o.num)}</td>
        <td><b>${esc(o.customer || "—")}</b></td><td class="r num nowrap"><b>${money(o.sum)}</b></td><td class="nowrap">${cell(o)}</td></tr>`).join("")
      : `<tr><td colspan="5" class="empty">${esc(t("no_orders"))}</td></tr>`}</tbody>
    </table></div></div>`;
  $("#payClose", box).addEventListener("click", () => { S.livePay = null; S.livePayWo = ""; $$(".pay-row", view).forEach(x => x.classList.remove("on")); box.innerHTML = ""; });
  $("#payExport", box).addEventListener("click", () => {
    const out = [[t("date"), t("time"), t("order_no"), t("customer"), t("amount"), t("waybill")]];
    d.orders.forEach(o => out.push([o.day, o.time, o.num, o.customer, o.sum, status(o)]));
    exportXlsx(`${d.name}-${range.from}_${range.to}.xlsx`, String(d.name).slice(0, 30), out);
  });
}

// One write-off reason (ჩამოწერის აქტი): every act of the period with its products, at cost.
async function renderWriteoffDetail(view, box, range, fresh) {
  const name = S.livePay, kind = S.livePayWo;
  box.innerHTML = `<div class="panel"><div class="loading">${esc(t("loading"))}</div></div>`;
  let d;
  try { d = await loadSyrve("writeoff", `${rangeQuery(range)}&kind=${encodeURIComponent(kind)}`, fresh); }
  catch (e) { box.innerHTML = `<div class="notice bad">${esc(t("syrve_error"))}: ${esc(e.message)}</div>`; return; }
  if (S.livePay !== name) return; // another row was clicked meanwhile
  const multiDay = range.from !== range.to;
  const when = a => `${multiDay ? esc(dm(a.at.slice(0, 10))) + " " : ""}${esc(a.at.slice(11, 16))}`;
  const items = a => a.items.map(i => `${esc(i.name)} × ${i.amount % 1 ? i.amount.toFixed(3).replace(/0+$/, "") : i.amount}${i.unit ? " " + esc(i.unit) : ""} <span class="muted">(${money(i.sum)})</span>`).join(" · ");
  box.innerHTML = `<div class="panel pay-detail">
    <div class="panel-head"><h3>${esc(d.name || name)} · ${esc(rangeLabel(range))}</h3>
      <div class="actions"><span class="num"><b>${money(d.total)}</b> · ${d.acts.length} ${esc(t("wo_acts"))}</span>
      <button class="btn small" id="payExport">${esc(t("export"))}</button><button class="btn small ghost" id="payClose">✕ ${esc(t("close"))}</button></div></div>
    <div class="table-wrap"><table class="pay-orders">
      <thead><tr><th>${esc(multiDay ? t("date") : t("time"))}</th><th>${esc(t("act_no"))}</th><th>${esc(t("items_col"))}</th><th>${esc(t("comment"))}</th><th>${esc(t("store"))}</th><th class="r">${esc(t("amount"))}</th></tr></thead>
      <tbody>${d.acts.length ? d.acts.map(a => `<tr>
        <td class="nowrap num">${when(a)}</td><td class="num">${esc(a.num)}</td>
        <td><div class="items-line small">${items(a) || "—"}</div></td>
        <td class="small">${esc(a.comment)}</td><td class="small">${esc(a.store)}</td>
        <td class="r num nowrap"><b>${money(a.sum)}</b></td></tr>`).join("")
      : `<tr><td colspan="6" class="empty">${esc(t("no_acts"))}</td></tr>`}</tbody>
    </table></div></div>`;
  $("#payClose", box).addEventListener("click", () => { S.livePay = null; S.livePayWo = ""; $$(".pay-row", view).forEach(x => x.classList.remove("on")); box.innerHTML = ""; });
  $("#payExport", box).addEventListener("click", () => {
    const out = [[t("date"), t("time"), t("act_no"), t("items_col"), t("comment"), t("store"), t("amount")]];
    d.acts.forEach(a => out.push([a.at.slice(0, 10), a.at.slice(11, 16), a.num, a.items.map(i => `${i.name} × ${i.amount} (${i.sum})`).join("; "), a.comment, a.store, a.sum]));
    exportXlsx(`${kind}-${range.from}_${range.to}.xlsx`, String(d.name || name).slice(0, 30), out);
  });
}

async function renderPayDetail(view, range, fresh = false) {
  const box = $("#payDetail", view);
  if (!box) return;
  const name = S.livePay;
  if (!name) { box.innerHTML = ""; return; }
  if (S.livePayWo) return renderWriteoffDetail(view, box, range, fresh);
  box.innerHTML = `<div class="panel"><div class="loading">${esc(t("loading"))}</div></div>`;
  let d;
  try { d = await loadSyrve("paytype", `${rangeQuery(range)}&name=${encodeURIComponent(name)}`, fresh); }
  catch (e) { box.innerHTML = `<div class="notice bad">${esc(t("syrve_error"))}: ${esc(e.message)}</div>`; return; }
  if (S.livePay !== name) return; // another type was clicked meanwhile
  if (d.b2b) return renderB2B(box, view, d, range);

  const multiDay = range.from !== range.to;
  const withCustomer = d.orders.filter(o => o.customer);
  const showWb = /b2b/i.test(name) && withCustomer.length > 0; // waybills matter only for B2B sales
  const wbCell = o => {
    if (!o.customer) return "";
    if (d.waybillError) return `<span class="muted small">—</span>`;
    if (!o.waybill) return `<span class="pill bad">✗ ${esc(t("wb_missing"))}</span>`;
    const diff = Math.abs(o.waybill.amount - o.sum) > 1;
    return `<span class="pill ${diff ? "warn" : "good"}">✓ № ${esc(o.waybill.number)}</span>
      <div class="muted small">${money(o.waybill.amount)}${diff ? " · " + esc(t("wb_diff")) : ""}</div>`;
  };
  const itemsLine = o => {
    if (!o.items.length) return "";
    const shown = o.items.slice(0, 8).map(i => `${esc(i.name)} × ${i.qty % 1 ? i.qty.toFixed(2) : i.qty} <span class="muted">(${money(i.sum)})</span>`).join(" · ");
    return `<div class="items-line small">${shown}${o.items.length > 8 ? " · " + esc(t("more_items").replace("{n}", o.items.length - 8)) : ""}</div>`;
  };

  // per customer: what each buyer took in total
  let customersHtml = "";
  if (withCustomer.length) {
    const by = new Map();
    for (const o of withCustomer) {
      const c = by.get(o.customer) || { name: o.customer, orders: 0, sum: 0, wb: 0, items: new Map() };
      c.orders++; c.sum += o.sum; if (o.waybill) c.wb++;
      for (const i of o.items) { const x = c.items.get(i.name) || { qty: 0, sum: 0 }; x.qty += i.qty; x.sum += i.sum; c.items.set(i.name, x); }
      by.set(o.customer, c);
    }
    customersHtml = `<div class="panel-body"><h4 class="sub-h">${esc(t("by_customer"))}</h4><div class="table-wrap"><table>
      <thead><tr><th>${esc(t("customer"))}</th><th>${esc(t("products"))}</th><th class="r">${esc(t("orders"))}</th><th class="r">${esc(t("amount"))}</th>${showWb ? `<th>${esc(t("waybill"))}</th>` : ""}</tr></thead>
      <tbody>${[...by.values()].sort((a, b) => b.sum - a.sum).map(c => `<tr><td><b>${esc(c.name)}</b></td>
        <td class="small">${[...c.items].sort((a, b) => b[1].sum - a[1].sum).map(([nm, x]) => `${esc(nm)} × ${Math.round(x.qty * 100) / 100}`).join(" · ") || "—"}</td>
        <td class="r num">${c.orders}</td><td class="r num nowrap"><b>${money(c.sum)}</b></td>
        ${showWb ? `<td class="nowrap"><span class="pill ${d.waybillError ? "neutral" : c.wb === c.orders ? "good" : "bad"}">${esc(t("wb_of").replace("{a}", c.wb).replace("{b}", c.orders))}</span></td>` : ""}</tr>`).join("")}</tbody>
    </table></div></div>`;
  }

  box.innerHTML = `<div class="panel pay-detail">
    <div class="panel-head"><h3>${esc(payName(name))} · ${esc(rangeLabel(range))}</h3>
      <div class="actions"><span class="num"><b>${money(d.total)}</b> · ${d.orders.length} ${esc(t("orders").toLowerCase())}</span>
      <button class="btn small" id="payExport">${esc(t("export"))}</button><button class="btn small ghost" id="payClose">✕ ${esc(t("close"))}</button></div></div>
    ${d.waybillError ? `<div class="notice bad" style="margin:12px 16px 0">rs.ge: ${esc(d.waybillError)}</div>` : ""}
    ${d.itemsError ? `<div class="notice" style="margin:12px 16px 0">${esc(d.itemsError)}</div>` : ""}
    ${customersHtml}
    <div class="table-wrap"><table class="pay-orders">
      <thead><tr><th>${esc(multiDay ? t("date") : t("time"))}</th><th>${esc(t("order_no"))}</th><th>${esc(t("customer"))} / ${esc(t("products"))}</th><th>${esc(t("cashier"))}</th><th class="r">${esc(t("amount"))}</th>${showWb ? `<th>${esc(t("waybill"))}</th>` : ""}</tr></thead>
      <tbody>${d.orders.length ? d.orders.map(o => `<tr>
        <td class="nowrap num">${multiDay ? esc(dm(o.day)) + " " : ""}${esc(o.time)}</td><td class="num">${esc(o.num)}</td>
        <td>${o.customer ? `<b>${esc(o.customer)}</b>` : ""}${itemsLine(o)}</td>
        <td class="small">${esc(o.cashier)}</td><td class="r num nowrap"><b>${money(o.sum)}</b></td>
        ${showWb ? `<td class="nowrap">${wbCell(o)}</td>` : ""}</tr>`).join("")
      : `<tr><td colspan="6" class="empty">${esc(t("no_orders"))}</td></tr>`}</tbody>
    </table></div></div>`;
  $("#payClose", box).addEventListener("click", () => { S.livePay = null; S.livePayWo = ""; $$(".pay-row", view).forEach(x => x.classList.remove("on")); box.innerHTML = ""; });
  $("#payExport", box).addEventListener("click", () => {
    const out = [[t("date"), t("time"), t("order_no"), t("customer"), t("cashier"), t("amount"), t("products"), t("waybill")]];
    d.orders.forEach(o => out.push([o.day, o.time, o.num, o.customer, o.cashier, o.sum,
      o.items.map(i => `${i.name} × ${i.qty}`).join("; "), !showWb ? "" : o.waybill ? o.waybill.number : o.customer && !d.waybillError ? t("wb_missing") : ""]));
    if (!showWb) out.forEach(row => row.pop());
    exportXlsx(`${name}-${range.from}_${range.to}.xlsx`, String(name).slice(0, 30), out);
  });
}

// ====================== 4. MONTHLY INCOME ======================
async function renderMonthly(view, demo) {
  if (!view.dataset.moLoaded) view.innerHTML = demo + `<div class="loading">${esc(t("loading"))}</div>`;
  const [r, fx, vr, apps, staff, sal] = await Promise.all([loadSyrve("monthly"), loadData("fixed"), loadData("variable"), loadApps().catch(e => ({ error: e.message })), loadData("staff"), loadSalaries()]);
  if (S.tab !== "monthly") return;
  const links = salLinks(staff, sal);
  const today = todayISO();
  const rows = r.months.map(m => { const A = appsMonth(apps, r, m.month), F = fixedTotals(fx, links, m.month); return { ...m, A, fixedEst: F.est, ...monthProfit(m, F.total, vr, A, today) }; });
  const cur = rows[rows.length - 1] || { income: 0, profit: 0, day: null };
  const prev = rows[rows.length - 2] || { income: 0 };
  const change = prev.income ? Math.round((cur.income - prev.income) / prev.income * 100) : null;
  const approx = m => (m.appsEst ? ` <span class="ap-approx">${esc(t("ap_approx"))}</span>` : "");
  const days = m => t("fx_days").replace("{d}", m.day).replace("{n}", m.days);
  const run = cur.day !== null && cur.day !== undefined;

  view.dataset.moLoaded = "1";
  view.innerHTML = demo + head(t("tab_monthly"), t("monthly_sub"), `<button class="btn" id="moExport" data-assist="dashboard.monthly.export">${esc(t("export"))}</button>`) +
    `<div class="cards">
      ${card(t("this_month"), money(cur.income), cur.month ? esc(monthLabel(cur.month)) : "", "hero")}
      ${card(t("last_month"), money(prev.income), prev.month ? esc(monthLabel(prev.month)) + (change !== null ? ` · ${change >= 0 ? "+" : "−"}${Math.abs(change)}%` : "") : "")}
      ${card(t(run ? "profit_so_far" : "profit_this_month"), money(cur.profit), [run ? esc(t("fixed_short")) + " " + esc(days(cur)) : "", cur.appsEst || cur.fixedEst ? esc(t("ap_approx")) : ""].filter(Boolean).join(" · "), cur.profit >= 0 ? "good" : "bad")}
      ${run ? card(t("expected_profit"), money(cur.expected), esc(t("ap_approx")), cur.expected >= 0 ? "good" : "bad") : ""}
      ${card(t("vat_sales"), money(cur.vat), esc(t("vat_inside")))}
      ${card(t("vat_after"), money(cur.afterVat), cur.appsEst || cur.fixedEst ? esc(t("ap_approx")) : "", cur.afterVat >= 0 ? "good" : "bad")}
    </div>
    ${sal.error ? `<div class="notice bad">${esc(t("sal_failed"))}</div>` : ""}
    <div id="apStatus">${appsStatus(apps)}</div>
    <div class="panel"><div class="table-wrap"><table class="edit mo-table">
      <thead><tr><th>${esc(t("month"))}</th><th class="r">${esc(t("income"))}</th><th class="r">${esc(t("cash"))}</th><th class="r">${esc(t("card"))}</th><th class="r">${esc(t("food_cost"))}</th><th class="r">${esc(t("writeoffs"))}</th><th class="r">${esc(t("fixed"))}</th><th class="r">${esc(t("variable"))}</th><th class="r">${esc(t("apps_cost"))}</th><th class="r">${esc(t("profit"))}</th></tr></thead>
      <tbody>${rows.slice().reverse().map(m => `<tr class="mo-row" data-month="${m.month}">
        <td><button type="button" class="mo-open" aria-expanded="false"><span class="mo-arrow">▸</span> ${esc(monthLabel(m.month))}</button></td><td class="r num"><b>${money(m.income)}</b></td><td class="r num">${money(m.cash)}</td><td class="r num">${money(m.card)}</td>
        <td class="r num">${money(m.food)}</td><td class="r num">${m.woFailed ? `<span class="muted">—</span>` : money(m.writeoff)}</td><td class="r num">${money(m.fixed)}${m.fixedEst ? ` <span class="ap-approx">${esc(t("fx_approx"))}</span>` : ""}${m.day !== null ? `<small class="mo-vat">${esc(days(m))}</small>` : ""}</td><td class="r num">${money(m.variable)}</td>
        <td class="r num">${m.hasApps ? money(m.appsCost) + approx(m) : `<span class="muted">—</span>`}</td>
        <td class="r num"><b style="color:var(${m.profit >= 0 ? "--good" : "--bad"})">${money(m.profit)}</b><small class="mo-vat">${esc(t("vat_word"))} ${money(m.vat)}</small><small class="mo-vat">${esc(t("vat_after_short"))} <b style="color:var(${m.afterVat >= 0 ? "--good" : "--bad"})">${money(m.afterVat)}</b></small>${m.expected !== null ? `<small class="mo-vat">${esc(t("expected_profit"))} ${money(m.expected)}</small>` : ""}</td></tr>`).join("")}</tbody>
    </table></div></div>
    <div id="moDetail"></div>
    <div class="panel"><div class="panel-head"><h3>${esc(t("income_by_month"))}</h3></div><div class="panel-body">
      ${barChart(rows.map(m => ({ label: monthLabel(m.month, true), value: m.income, tip: `${monthLabel(m.month)}: ${money(m.income)}` })), { height: 240, width: panelWidth(false) })}
    </div></div>
    ${r.costError ? `<p class="notice">${esc(t("cost_fallback"))}</p>` : ""}
    ${rows.some(m => m.woFailed) ? `<p class="notice">${esc(t("wo_load_failed"))}</p>` : ""}
    <p class="muted small">${esc(t("vat_note"))}</p>
    <p class="muted small">${esc(t("monthly_note"))}</p>
    <p class="muted small">${esc(t("fx_by_day_note"))}</p>`;
  wireChartHover(view);
  const open = (ym, scroll) => {
    S.moOpen = ym;
    $$(".mo-row", view).forEach(tr => {
      const on = tr.dataset.month === ym;
      tr.classList.toggle("on", on);
      $(".mo-open", tr).setAttribute("aria-expanded", on);
      $(".mo-arrow", tr).textContent = on ? "▾" : "▸";
    });
    const box = $("#moDetail", view), m = rows.find(x => x.month === ym);
    box.innerHTML = m ? writeoffDetail(m) + appsDetail(m, apps, r) : "";
    $$("[data-ap-orders]", box).forEach(b => b.addEventListener("click", () => showAppOrders(b, apps.inv.find(i => i.id === b.dataset.apOrders))));
    if (m && scroll) box.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  $$(".mo-row", view).forEach(tr => tr.addEventListener("click", () => open(S.moOpen === tr.dataset.month ? "" : tr.dataset.month, true)));
  if (S.moOpen) open(S.moOpen, false);
  $("#moExport", view).addEventListener("click", () => {
    const out = [[t("month"), t("income"), t("cash"), t("card"), t("food_cost"), t("writeoffs"), t("fixed"), t("variable"), t("apps_cost"), t("profit"), t("vat_sales"), t("vat_after"), t("expected_profit"), ...APP_SRCS.flatMap(a => [`${t(a)}: ${t("ap_sales")}`, `${t(a)}: ${t("ap_cost")}`])]];
    rows.forEach(m => out.push([monthLabel(m.month), m.income, m.cash, m.card, m.food, m.woFailed ? "" : m.writeoff, +m.fixed.toFixed(2), m.variable, m.hasApps ? m.appsCost : "", +m.profit.toFixed(2), +m.vat.toFixed(2), +m.afterVat.toFixed(2),
      m.expected === null ? "" : +m.expected.toFixed(2), ...APP_SRCS.flatMap(a => (m.A ? [m.A.apps[a].sales, m.A.apps[a].cost] : ["", ""]))]));
    exportXlsx(`monthly-income.xlsx`, t("tab_monthly"), out);
  });
  if (apps.todo?.length && !S.appsTried) readAppDocs(() => { const b = $("#apStatus"); if (b) b.innerHTML = appsStatus(S.apps); })
    .then(() => { if (S.tab === "monthly") renderMonthly(view, demo).catch(() => {}); }).catch(e => toast(e.message));
}

// ── what Wolt / Glovo / Bolt keep (invoices.js reads the files, apps.js keeps the numbers) ──
const APP_SRCS = ["wolt", "glovo", "bolt"];
const APP_KINDS = ["takeaway", "delivery", "commission", "plus", "adds", "ads", "campfee", "credits", "refund", "platform", "other", "share"];
const PDFJS = "/vendor/pdfjs-3.11.174/"; // our own copy (task 0.12); the fingerprints below are the published ones, checked when it was copied
const PDFJS_SRI = ["sha384-/1qUCSGwTur9vjf/z9lmu/eCUYbpOTgSjmpbMQZ1/CtX2v/WcAIKqRv+U1DUCG6e", "sha384-SnzOobpRMLXZ52iJvZm/C0fYw0OQemTXzTjIsdsfMcrCtCEe9qgzxTd3RSklO5x2"];

async function loadApps(fresh = false) {
  if (S.apps && !fresh && Date.now() - S.apps._got < 10 * 60e3) return S.apps;
  const r = await api(`/apps?v=${AppInvoices.VERSION}`);
  return (S.apps = { ...r, _got: Date.now() });
}
const appsMonth = (apps, monthly, ym) => (apps?.inv && monthly?.apps ? AppInvoices.month(apps.inv, monthly.apps, ym) : null);

// pdf.js, only when there is something to read
let pdfLib = null;
function loadPdfLib() {
  return pdfLib = pdfLib || (async () => {
    await new Promise((res, rej) => {
      const el = document.createElement("script");
      el.src = PDFJS + "pdf.min.js"; el.integrity = PDFJS_SRI[0]; el.crossOrigin = "anonymous";
      el.onload = res; el.onerror = () => rej(new Error("pdf.js didn't load"));
      document.head.appendChild(el);
    });
    const w = await fetch(PDFJS + "pdf.worker.min.js", { integrity: PDFJS_SRI[1] });
    window.pdfjsLib.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([await w.blob()], { type: "text/javascript" }));
    return window.pdfjsLib;
  })().catch(e => { pdfLib = null; throw e; });
}
async function docBytes(fid) {
  const res = await fetch(`${API}/docs/file?fid=${encodeURIComponent(fid)}`, { credentials: "same-origin" });
  if (res.status === 401) { showLogin(); throw new Error("unauthorized"); }
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.arrayBuffer();
}
async function pdfRows(bytes) {
  const pdf = await window.pdfjsLib.getDocument({ data: bytes }).promise;
  const rows = [];
  try {
    for (let p = 1; p <= pdf.numPages; p++) rows.push(...AppInvoices.rowsOf((await (await pdf.getPage(p)).getTextContent()).items));
  } finally { pdf.destroy(); }
  return rows;
}

// reads the invoices the server has no numbers for; → how many were read
function readAppDocs(progress = () => {}) {
  if (DEMO || S.appsReading) return S.appsReading?.job || Promise.resolve(0);
  const todo = S.apps.todo.slice(), st = S.appsReading = { d: 0, n: todo.length };
  S.appsTried = true; // one round per visit: what fails because of the connection waits for the next visit
  st.job = (async () => {
    let done = [], read = 0;
    const save = async () => {
      const items = done; done = [];
      if (items.length) read += (await api("/apps/parsed", { method: "POST", body: { v: AppInvoices.VERSION, items } })).saved;
    };
    const worker = async () => {
      for (let d; (d = todo.shift());) {
        let bytes = null;
        try { bytes = await Promise.all(d.files.filter(f => /\.pdf$/i.test(f.name) && !/sales_report/i.test(f.name)).map(f => docBytes(f.fid))); }
        catch (e) { if (e.message === "unauthorized") throw e; } // the connection, not the file: another time
        if (bytes) {
          try {
            const files = [];
            for (const b of bytes) files.push(await pdfRows(b));
            done.push({ id: d.id, rec: AppInvoices.read(d.src, files) });
          } catch (e) { done.push({ id: d.id, err: e.message }); }
        }
        st.d++; progress();
      }
    };
    try {
      await loadPdfLib();
      await Promise.all([worker(), worker(), worker(), worker()]);
      await save();
    } finally { S.appsReading = null; }
    await loadApps(true);
    return read;
  })();
  progress();
  return st.job;
}

function appsStatus(apps) {
  const out = [];
  if (apps.error) out.push(`<p class="notice bad">${esc(t("ap_load_failed"))}: ${esc(apps.error)}</p>`);
  if (S.appsReading) out.push(`<p class="notice"> ${esc(t("ap_reading").replace("{d}", S.appsReading.d).replace("{n}", S.appsReading.n))}</p>`);
  else if (apps.failed?.length) out.push(`<p class="notice">${esc(t("ap_failed").replace("{n}", apps.failed.length))}</p>`);
  return out.join("");
}

// the month's write-offs by reason (subtracted from the profit)
function writeoffDetail(m) {
  if (!m.writeoff) return "";
  return `<div class="panel"><div class="panel-head"><h3>${esc(t("writeoffs"))} — ${esc(monthLabel(m.month))}</h3></div><div class="panel-body"><div class="cards ap-cards">
    ${WO_KINDS.map(k => card(t("wo_" + k), money(m.writeoffs[k]), "", "")).join("")}
    ${card(t("ap_total"), money(m.writeoff), "", "bad")}</div></div></div>`;
}
// the open month: the three services side by side, then every invoice with its check
function appsDetail(m, apps, monthly) {
  const title = `<div class="panel-head"><h3>${esc(t("ap_title"))} — ${esc(monthLabel(m.month))}</h3></div>`;
  if (!m.A) {
    const first = apps.inv?.length ? AppInvoices.firstMonth(apps.inv) : "";
    return `<div class="panel ap">${title}<div class="panel-body"><p class="muted">${esc(apps.error ? t("ap_load_failed") : t("ap_none").replace("{m}", first ? monthLabel(first) : "—"))}</p></div></div>`;
  }
  const { apps: A, total: T0 } = m.A, cols = [...APP_SRCS.map(a => A[a]), T0];
  const pc = (a, b) => (b ? (Math.round(a / b * 1000) / 10).toFixed(1) : "0");
  const none = `<span class="muted">—</span>`;
  const cells = f => cols.map((c, i) => `<td class="r num${i === 3 ? " ap-sum" : ""}">${f(c, i) || none}</td>`).join("");
  const row = (label, f, cls = "", sign = 1) => (cols.some(f) ? `<tr class="${cls}"><td>${label}</td>${cells(c => (f(c) ? money(sign * f(c)) : ""))}</tr>` : "");
  const kinds = T0.lines.slice().sort((a, b) => APP_KINDS.indexOf(a.k) - APP_KINDS.indexOf(b.k));
  const lineOf = (c, l) => c.lines.find(x => x.k === l.k && x.label === l.label)?.amt || 0;
  const est = cols.some(c => c.est);
  const list = apps.inv.filter(i => A[i.src].ids.includes(i.id)).sort((a, b) => b.from.localeCompare(a.from) || APP_SRCS.indexOf(a.src) - APP_SRCS.indexOf(b.src));
  const unseen = apps.bank?.on ? APP_SRCS.filter(a => !apps.bank.seen?.[a] && list.some(i => i.src === a)) : [];
  const reading = apps.bank?.on && (!apps.bank.started || apps.bank.readTo < shiftDay(todayISO(), -6));
  return `<div class="panel ap">${title}<div class="panel-body">
    <div class="cards ap-cards">
      ${m.hasApps ? card(t("ap_sales"), money(T0.sales), "", "") : card(t("ap_net"), money(T0.net), esc(t("ap_head_inv")), "")}
      ${!m.hasApps ? card(t("ap_deducted"), money(T0.billed), esc(t("ap_of_sales").replace("{p}", pc(T0.billed, T0.net))), "bad") : card(t("ap_deducted"), money(T0.cost), esc(t("ap_of_sales").replace("{p}", pc(T0.cost, T0.sales))) + (est ? ` · ${esc(t("ap_approx"))}` : ""), "bad")}
      ${card(t("ap_left"), money(m.hasApps ? T0.sales - T0.cost : T0.net - T0.billed), "", "good")}
    </div>
    ${T0.outside ? `<p class="notice">${esc(t("ap_outside_note"))}</p>` : ""}
    <div class="table-wrap"><table class="edit ap-table">
      <thead><tr><th></th>${APP_SRCS.map(a => `<th class="r"><span class="pill doc-app ${a}">${esc(t(a))}</span></th>`).join("")}<th class="r">${esc(t("ap_total"))}</th></tr></thead>
      <tbody>
        <tr><td><b>${esc(t("ap_sales"))}</b></td>${cells(c => (c.sales ? `<b>${money(c.sales)}</b>` : ""))}</tr>
        <tr class="ap-head"><td colspan="5">${esc(t("ap_head_inv"))}</td></tr>
        ${row(esc(t("ap_gross")), c => c.gross)}
        ${row(esc(t("ap_promo")), c => c.promo, "", -1)}
        ${row(`<b>${esc(t("ap_net"))}</b>`, c => c.net)}
        ${kinds.map(l => row(esc(l.label || t("ap_k_" + l.k)), c => lineOf(c, l), "ap-line", -1)).join("")}
        ${row(esc(t("ap_adds")), c => c.adds, "ap-line")}
        ${row(esc(t("ap_billed")), c => c.billed, "", -1)}
        ${row(esc(t("ap_vat")), c => c.vat, "ap-line muted", -1)}
        ${row(esc(t("ap_outside")), c => c.outside, "ap-line")}
        ${est ? `<tr><td>${esc(t("ap_est").replace("{p}", pc(T0.est, T0.estSales)))} <span class="ap-approx">${esc(t("ap_approx"))}</span></td>${cells((c, i) => (c.est ? `${money(-c.est)}<div class="hint">${esc(i < 3 ? t("ap_est_days").replace("{d}", c.estDays).replace("{s}", money(c.estSales)) : money(c.estSales))}</div>` : ""))}</tr>` : ""}
        ${row(esc(t("ap_cost")), c => c.cost, "ap-total", -1)}
        <tr><td>${esc(t("ap_pct"))}</td>${cells(c => (c.sales ? pc(c.cost, c.sales) + "%" : ""))}</tr>
        ${row(esc(t("ap_cash")), c => c.cash, "ap-line muted")}
        ${row(esc(t("ap_payout")), c => c.payout)}
      </tbody></table></div>
    <p class="muted small">${esc(t("ap_wolt_share"))}</p>
    <h4 class="ap-h4">${esc(t("ap_invoices"))}</h4>
    <p class="muted small">${esc(t("ap_inv_hint"))}</p>
    ${reading ? `<p class="notice"> ${esc(t("ap_bank_reading").replace("{d}", dmyShort(apps.bank.started ? apps.bank.readTo : apps.bank.from)))}</p>` : unseen.length ? `<p class="notice">${esc(t("ap_bank_unseen").replace("{a}", unseen.map(t).join(", ")))}</p>` : ""}
    <div class="table-wrap"><table class="edit ap-inv">
      <thead><tr><th>${esc(t("ap_app"))}</th><th>${esc(t("ap_period"))}</th><th class="r">${esc(t("ap_c_inv"))}</th><th class="r">${esc(t("ap_c_syrve"))}</th><th class="r">${esc(t("ap_c_ded"))}</th><th class="r">${esc(t("ap_c_pay"))}</th><th class="r">${esc(t("ap_c_bank"))}</th><th>${esc(t("ap_c_state"))}</th></tr></thead>
      <tbody>${list.map(i => appInvRow(i, AppInvoices.check(i, monthly.apps, apps.bank, todayISO()))).join("")}</tbody>
    </table></div>
  </div></div>`;
}
function appInvRow(i, c) {
  const ded = i.lines.reduce((a, l) => a + l.amt, 0);
  const notes = [];
  if (c.sales === "bad") notes.push(`${t("ap_s_diff").replace("{d}", money(Math.abs(c.diff)))} — ${t(c.diff > 0 ? "ap_more_inv" : "ap_more_syrve")}`);
  if (c.money === "late") notes.push(t("ap_s_late"));
  if (!notes.length) notes.push(t(c.state === "good" ? "ap_s_good" : c.state === "part" ? (c.money === "ok" ? "ap_s_part" : "ap_s_nosyrve") : c.money === "wait" ? "ap_s_wait" : c.money === "reading" ? "ap_s_reading" : c.sales === "na" && !i.corr ? "ap_s_nosyrve" : "ap_s_nobank"));
  const [cls, icon] = { good: ["good", "✓"], bad: ["bad", "✕"], wait: ["warn", "…"], part: ["neutral", "✓"] }[c.state];
  return `<tr>
    <td><span class="pill doc-app ${i.src}">${esc(t(i.src))}</span></td>
    <td class="nowrap">${i.corr ? `${esc(t("ap_corr"))} ${dmyShort(i.from)}` : `${dm(i.from)} – ${dmyShort(i.to)}`}</td>
    <td class="r num">${money(i.net)}${c.addsIn ? `<div class="hint">+ ${money(i.adds)}</div>` : ""}</td>
    <td class="r num">${c.syrve === null ? `<span class="muted">—</span>` : money(c.syrve)}</td>
    <td class="r num">${money(ded)}${i.net ? `<div class="hint">${(Math.round(ded / i.net * 1000) / 10).toFixed(1)}%</div>` : ""}</td>
    <td class="r num">${i.payout > 0 ? `<b>${money(i.payout)}</b>` : `<span class="muted">${esc(t("ap_nothing_due"))}</span>`}</td>
    <td class="r num">${i.bank ? `${money(i.bank.amount)}<div class="hint">${dmyShort(i.bank.date)}${i.bank.with ? ` · ${esc(t("ap_with").replace("{n}", i.bank.with))}` : ""}</div>` : `<span class="muted">—</span>`}</td>
    <td><span class="pill ${cls}">${icon} ${esc(notes.join(" · "))}</span>${c.sales === "bad" ? `<div><button type="button" class="btn ghost small" data-ap-orders="${esc(i.id)}">${esc(t("ap_orders"))}</button></div>` : ""}</td>
  </tr>`;
}

// the orders behind a red invoice: the app's list against Syrve's, read only when asked
async function appOrders(i) {
  const rx = i.src === "wolt" ? /sales_report/i : i.src === "glovo" ? /\.xlsx$/i : /\.pdf$/i;
  const files = i.files.filter(f => rx.test(f.name));
  if (!files.length) return null;
  let list = [];
  if (i.src === "glovo") {
    const wb = XLSX.read(await docBytes(files[0].fid));
    list = AppInvoices.ordersGlovo(XLSX.utils.sheet_to_json(wb.Sheets[wb.SheetNames[0]], { header: 1, raw: true, defval: "" }));
  } else {
    await loadPdfLib();
    const rows = [];
    for (const f of files) rows.push(await pdfRows(await docBytes(f.fid)));
    list = AppInvoices[i.src === "wolt" ? "ordersWolt" : "ordersBolt"](rows);
  }
  if (!list.length) return null;
  const name = { wolt: "Wolt", glovo: "Glovo", bolt: "Bolt" }[i.src] + " Integration"; // as Syrve calls the pay type
  const s = await loadSyrve("paytype", `?from=${i.from}&to=${i.to}&name=${encodeURIComponent(name)}`);
  return AppInvoices.compareOrders(list, s.orders.filter(o => Math.abs(o.sum) > 0.005));
}
async function showAppOrders(btn, i) {
  const tr = btn.closest("tr"), next = tr.nextElementSibling;
  if (next?.classList.contains("ap-orders")) { next.remove(); btn.textContent = t("ap_orders"); return; }
  const box = document.createElement("tr");
  box.className = "ap-orders";
  box.innerHTML = `<td colspan="8"><div class="muted">${esc(t("loading"))}</div></td>`;
  tr.after(box); btn.textContent = t("ap_orders_hide");
  let html;
  try {
    const c = DEMO ? demoOrders() : await appOrders(i);
    const who = o => `${dm(o.day)} ${esc(o.time || "")} · ${esc(o.id || (o.num ? "№ " + o.num : ""))}`.replace(/ · $/, "");
    const part = (title, list, f) => (list.length ? `<div class="ap-part"><b>${esc(title)} (${list.length})</b><ul>${list.map(f).join("")}</ul></div>` : "");
    html = !c ? `<p class="muted">${esc(t("ap_orders_nofile"))}</p>`
      : !c.onlyInvoice.length && !c.onlySyrve.length && !c.changed.length ? `<p>${esc(t("ap_orders_same"))}</p>`
      : `<div class="ap-parts">${part(t("ap_only_inv"), c.onlyInvoice, o => `<li>${who(o)} — <b class="num">${money(o.sum)}</b></li>`)}
        ${part(t("ap_only_syrve"), c.onlySyrve, o => `<li>${who(o)} — <b class="num">${money(o.sum)}</b></li>`)}
        ${part(t("ap_changed"), c.changed, x => `<li>${who(x.a)} → ${who(x.b)} — ${esc(t("ap_c_inv"))} <b class="num">${money(x.a.sum)}</b>, ${esc(t("ap_c_syrve"))} <b class="num">${money(x.b.sum)}</b></li>`)}</div>
        <p class="muted small">${esc(t("ap_orders_note"))}</p>`;
  } catch (e) { html = `<p class="bad-text">${esc(t("load_failed"))}: ${esc(e.message)}</p>`; }
  if (box.isConnected) box.firstElementChild.innerHTML = html;
}

// made-up invoices for ?demo=1: four months back, one that differs, the newest without its money yet
async function demoApps() {
  const { apps } = await demoApi("/syrve/monthly");
  const inv = [], r2 = x => Math.round(x * 100) / 100;
  const add = (src, from, to) => {
    let net = 0;
    for (const [d, v] of Object.entries(apps[src])) if (d >= from && d <= to) net += v;
    if (!net) return;
    if (src === "glovo" && to > shiftDay(todayISO(), -25) && to < shiftDay(todayISO(), -14)) net += 35;
    const L = src === "wolt" ? [["takeaway", .01, 18], ["delivery", .06, 18], ["plus", .27, 18], ["ads", .03, 18], ["credits", .002, 18], ["refund", .003, 0]]
      : src === "glovo" ? [["commission", .283, 18], ["plus", .02, 18], ["ads", .04, 18], ["platform", .008, 18]] : [["commission", .23, 0], ["plus", .03, 0], ["share", -.06, 0], ["campfee", .013, 0]];
    const lines = L.map(([k, p, v]) => ({ k, amt: r2(net * p), vat: r2(net * p * v / 118) }));
    const promo = r2(net * .12), payout = r2(net - lines.reduce((a, l) => a + l.amt, 0)), paid = shiftDay(to, 6);
    inv.push({ id: src + from, src, no: "", from, to, due: "", gross: r2(net + promo), promo, net: r2(net), adds: 0, cash: 0, carry: 0, payout, lines, files: [], day: to, bank: paid <= todayISO() ? { date: paid, amount: payout } : null });
  };
  for (let k = 4; k >= 0; k--) {
    const ym = ymShift(ymNow(), -k), end = shiftDay(ymShift(ym, 1) + "-01", -1).slice(8);
    for (const [a, b] of [["01", "07"], ["08", "14"], ["15", "21"], ["22", end]]) if (`${ym}-${b}` < todayISO()) for (const src of APP_SRCS) add(src, `${ym}-${a}`, `${ym}-${b}`);
  }
  return { inv, todo: [], failed: [], bank: { on: true, started: true, from: "", readTo: todayISO(), seen: { wolt: 1, glovo: 1, bolt: 1 } } };
}
const demoOrders = () => ({ onlyInvoice: [{ day: shiftDay(todayISO(), -18), time: "21:34", id: "GEDEMO123", sum: 35 }], onlySyrve: [], changed: [] });

// ====================== MENU ======================
// What sold (ranked), price, recipe cost from Syrve and margin without VAT.
// Clicking a dish opens its recipe: a tree (semi-finished products can be opened) or a flat list
// of raw ingredients, plus a chart of when it sold.
// rounds half up like Syrve (1.335 → 1.34); 0.005 ₾ of salt isn't "0.00"
const m2 = v => { const x = n(v), d = x > 0 && x < 0.005 ? 3 : 2; return (Math.round((x + Number.EPSILON) * 10 ** d) / 10 ** d).toFixed(d) + " " + CURRENCY; };
const qtyFmt = v => String(Math.round(n(v) * 1000) / 1000);
const marginCls = m => (m === null ? "neutral" : m >= 65 ? "good" : m >= 50 ? "warn" : "bad");

// ── delivery prices (Wolt / Glovo / Bolt) in the Menu table ──
const DL_APPS = [["wolt", "Wolt"], ["glovo", "Glovo"], ["bolt", "Bolt"]];
const dmyShort = d => (d ? d.slice(8, 10) + "." + d.slice(5, 7) + "." + d.slice(0, 4) : "");
// one price when the apps agree, else the range; ▸ opens each app
function dlCell(d, open) {
  const ps = DL_APPS.map(([k]) => d.delivery?.[k]?.price).filter(v => v > 0);
  if (!ps.length) return `<span class="muted">—</span>`;
  const lo = Math.min(...ps), hi = Math.max(...ps);
  const txt = lo === hi ? m2(lo) : `${lo.toFixed(2)}–${hi.toFixed(2)} ${CURRENCY}`;
  return `<span class="dl-txt">${txt}</span> <button class="dl-btn" type="button" data-dl="${esc(d.id)}" aria-expanded="${open}">${open ? "▾" : "▸"}</button>`;
}
// margin and food cost on what the app charges now (promos included), after its commission (as in the hall: margin without VAT, food cost of the price with VAT)
function dlEconomics(price, cost, commPct) {
  const c = commPct === "" || commPct === null || commPct === undefined ? null : n(commPct);
  const net = price * (1 - (c || 0) / 100);
  if (!(net > 0) || cost === null) return { net, margin: null, food: null, c };
  const noVat = net / 1.18;
  return { net, c, margin: Math.round((noVat - cost) / noVat * 1000) / 10, food: Math.round(cost / net * 10000) / 100 };
}
function dlApps(d, comm, range) {
  return `<div class="dl-apps">${DL_APPS.map(([k, label]) => {
    const a = d.delivery?.[k];
    if (!a) return `<div class="dl-app off"><div class="dl-name">${label}</div><div class="muted small">${esc(t("not_sold_90"))}</div></div>`;
    const now = a.promo ? a.now : a.price;
    const e = dlEconomics(now, d.cost, comm[k]);
    return `<div class="dl-app"><div class="dl-name">${label}${a.promo ? ` <span class="pill warn">${esc(t("promo"))} −${a.promo}% — ${esc(t("now"))} ${m2(a.now)}</span>` : ""}</div>
      <div class="dl-price">${m2(a.price)}${d.price ? ` <span class="muted small">(${a.price >= d.price ? "+" : ""}${m2(a.price - d.price)})</span>` : ""}</div>
      <div class="small muted">${a.last < range.from ? `${esc(t("last_sold"))} ${dmyShort(a.last)}` : `${esc(t("sold_period"))}: ${qtyFmt(a.qty)}`}</div>
      <div class="dl-econ">${e.c !== null ? `<span class="small muted">${esc(t("after_comm"))} (${e.c}%): ${m2(e.net)}</span>` : `<span class="small muted">${esc(t("comm_missing"))}</span>`}
        <span><span class="pill ${marginCls(e.margin)}">${e.margin !== null ? e.margin.toFixed(1) + "%" : "—"}</span> <span class="small muted">${esc(t("margin"))}</span></span>
        <span><b>${e.food !== null ? e.food.toFixed(2) + "%" : "—"}</b> <span class="small muted">Food cost</span></span></div>
    </div>`;
  }).join("")}</div>`;
}

// ====================== recipe cards: Word download ======================
// The owner's card format („ფოკაჩა სენდვიჩის რეცეპტი.docx"): A4 landscape, four cards a page (2 × 2),
// a dark title bar, rows in two light shades, ingredient | amount, all bold and centred. The cards take the
// file's four colours in turn: green, orange, brown, navy.
// RC-CORE start (tests/test-rcdocx.mjs runs this part in Node)
const RC_PACKAGING = /ჩანთ|ფურცელ|ფურცლ|სტიკერ|ყუთ|ჭიქ|თავსახურ|ჩხირ|ხელსახოც|სალფეთ|კონტეინერ|საწრუპ|შეფუთვ|პაკეტ|ფოლგ|ჩანგალ|კოვზ/i;
// Syrve's names without „ნ/ფ", „*", „ნეტტო", „ნახევარფაბრიკატი"
const rcClean = s => String(s || "").replace(/ნ\s*[\/\\]\s*ფ\.?/g, " ").replace(/\*/g, " ").replace(/ნეტტო|ნახევარფაბრიკატი/g, " ")
  .replace(/\s+/g, " ").replace(/^[\s.,;:\-–]+|[\s.,;:\-–/]+$/g, "").trim();
// capitals for Latin letters only (upper-casing Georgian would turn it into Mtavruli)
const rcUpper = s => String(s).replace(/[a-z]+/g, m => m.toUpperCase());
const RC_FRAC = [[0.125, "1/8"], [0.25, "1/4"], [1 / 3, "1/3"], [0.5, "1/2"], [2 / 3, "2/3"], [0.75, "3/4"]];
// one portion's amount as on the card: kg → g, l → ml, pieces as fractions (0.25 шт → 1/4)
function rcAmount(qty, unit) {
  const u = String(unit || "").toLowerCase().trim(), q = n(qty), f1 = v => String(Math.round(v * 10) / 10);
  if (/^(кг|kg|კგ)$/.test(u)) return f1(q * 1000) + " g";
  if (/^(л|l|ლ|lt)$/.test(u)) return f1(q * 1000) + " ml";
  if (/^(г|гр|g|გ|გრ)$/.test(u)) return f1(q) + " g";
  if (/^(мл|ml|მლ)$/.test(u)) return f1(q) + " ml";
  if (/^(шт|ც|pc|pcs|порц)/.test(u)) {
    const w = Math.floor(q + 1e-9), fr = RC_FRAC.find(([v]) => Math.abs(v - (q - w)) < 0.01);
    if (fr) return w ? `${w} ${fr[1]}` : fr[1];
    return Math.abs(q - w) < 1e-9 ? `${w} ც` : f1(q) + " ც";
  }
  return `${f1(q)} ${unit || ""}`.trim();
}
// recipes { id: { name, lines: [{ id, name, unit, qty }] } } + typed names → the cards in `ids` order
function rcCards(ids, recipes, names, dishNames = {}) {
  const titles = names.titles || {}, prods = names.products || {}, cards = [], skipped = [];
  for (const id of ids) {
    const r = recipes[id], dish = dishNames[id] || (r && r.name) || id;
    const lines = (r && r.lines ? r.lines : []).filter(l => !RC_PACKAGING.test(l.name))
      .map(l => ({ pid: l.id, auto: rcClean(l.name) || l.name, text: prods[l.id] || rcClean(l.name) || l.name, amount: rcAmount(l.qty, l.unit) }));
    if (!lines.length) { skipped.push(dish.trim()); continue; }
    const auto = rcUpper(rcClean(dish) || dish.trim());
    cards.push({ id, auto, title: titles[id] || auto, lines });
  }
  return { cards, skipped };
}
// [title bar and border, row shade 1, row shade 2, amount colour]
const RC_COLORS = [["2D6A4F", "D8F3DC", "B7E4C7", "52B788"], ["D4521A", "F0D9B0", "F5E6C8", "D4521A"],
  ["7B3F00", "F0C9A8", "FAE5D3", "A04000"], ["1A3A5C", "D6E4F0", "AED6F1", "2471A3"]];
const rcX = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const RC_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
function rcRun(text, color, sz) {
  return `<w:r><w:rPr><w:rFonts w:ascii="Arial" w:eastAsia="Arial" w:hAnsi="Sylfaen" w:cs="Sylfaen"/><w:b/><w:bCs/><w:color w:val="${color}"/><w:sz w:val="${sz}"/><w:szCs w:val="${sz}"/></w:rPr><w:t xml:space="preserve">${rcX(text)}</w:t></w:r>`;
}
function rcCell(w, fill, mar, run, span) {
  return `<w:tc><w:tcPr><w:tcW w:w="${w}" w:type="dxa"/>${span ? `<w:gridSpan w:val="${span}"/>` : ""}<w:shd w:val="clear" w:color="auto" w:fill="${fill}"/>` +
    `<w:tcMar><w:top w:w="${mar}" w:type="dxa"/><w:left w:w="95" w:type="dxa"/><w:bottom w:w="${mar}" w:type="dxa"/><w:right w:w="95" w:type="dxa"/></w:tcMar></w:tcPr>` +
    `<w:p><w:pPr><w:spacing w:line="240" w:lineRule="auto"/><w:jc w:val="center"/><w:rPr><w:b/><w:bCs/></w:rPr></w:pPr>${run}</w:p></w:tc>`;
}
// one card (the i-th: its colours); up to 8 lines it is exactly the file's card (that is what fits a quarter page, checked in Word).
// A longer recipe gets lower rows and smaller text, and its row of the grid may grow (see rcDocumentXml): nothing is cut off.
function rcCardXml(c, i = 0) {
  const [dark, shade1, shade2, amountColor] = RC_COLORS[i % RC_COLORS.length];
  const k = c.lines.length, fit = k <= 8;
  const rowH = fit ? 532 : 380, sz = fit ? 25 : k <= 12 ? 22 : 19;
  const border = s => `<w:${s} w:val="single" w:sz="6" w:space="0" w:color="${dark}"/>`;
  return `<w:tbl><w:tblPr><w:tblW w:w="8001" w:type="dxa"/><w:jc w:val="center"/><w:tblBorders>${["top", "left", "bottom", "right", "insideH", "insideV"].map(border).join("")}</w:tblBorders>` +
    `<w:tblLayout w:type="fixed"/><w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr>` +
    `<w:tblGrid><w:gridCol w:w="5981"/><w:gridCol w:w="2020"/></w:tblGrid>` +
    `<w:tr><w:trPr><w:trHeight w:val="449"/><w:jc w:val="center"/></w:trPr>${rcCell(8001, dark, 95, rcRun(c.title, "FFFFFF", 26), 2)}</w:tr>` +
    c.lines.map((l, r) => {
      const fill = r % 2 ? shade2 : shade1;
      return `<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="${rowH}"/><w:jc w:val="center"/></w:trPr>` +
        rcCell(5981, fill, 35, rcRun(l.text, "202020", sz)) + rcCell(2020, fill, 35, rcRun(l.amount, amountColor, sz)) + "</w:tr>";
    }).join("") + "</w:tbl>";
}
function rcDocumentXml(cards) {
  const none = s => `<w:${s} w:val="single" w:sz="0" w:space="0" w:color="FFFFFF"/>`;
  const cell = (c, i) => `<w:tc><w:tcPr><w:tcW w:w="8079" w:type="dxa"/><w:tcMar><w:top w:w="0" w:type="dxa"/><w:left w:w="45" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="45" w:type="dxa"/></w:tcMar></w:tcPr>` +
    `<w:p><w:pPr><w:rPr><w:b/><w:bCs/></w:rPr></w:pPr></w:p>${c ? rcCardXml(c, i) + "<w:p><w:pPr><w:rPr><w:b/><w:bCs/></w:rPr></w:pPr></w:p>" : ""}</w:tc>`;
  let rows = "";
  for (let i = 0; i < cards.length; i += 2) {
    const tall = cards.slice(i, i + 2).some(c => c.lines.length > 8); // a long recipe: the row grows instead of cutting it
    rows += `<w:tr><w:trPr><w:cantSplit/><w:trHeight w:hRule="${tall ? "atLeast" : "exact"}" w:val="5471"/><w:jc w:val="center"/></w:trPr>${cell(cards[i], i)}${cell(cards[i + 1], i + 1)}</w:tr>`;
  }
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document xmlns:w="${RC_W}"><w:body>` +
    `<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:jc w:val="center"/><w:tblBorders>${["top", "left", "bottom", "right", "insideH", "insideV"].map(none).join("")}</w:tblBorders>` +
    `<w:tblLayout w:type="fixed"/><w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr>` +
    `<w:tblGrid><w:gridCol w:w="8079"/><w:gridCol w:w="8079"/></w:tblGrid>${rows}</w:tbl>` +
    // a tiny last paragraph, so a full page doesn't push an empty one after it
    `<w:p><w:pPr><w:spacing w:after="0" w:line="20" w:lineRule="exact"/><w:rPr><w:sz w:val="2"/></w:rPr></w:pPr></w:p>` +
    `<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="283" w:right="340" w:bottom="283" w:left="340" w:header="113" w:footer="113" w:gutter="0"/></w:sectPr></w:body></w:document>`;
}
// the .docx parts (a ZIP of XML files)
function rcDocxEntries(cards) {
  const te = new TextEncoder(), x = s => te.encode(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n` + s);
  const R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
  return [
    { name: "[Content_Types].xml", bytes: x(`<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>`) },
    { name: "_rels/.rels", bytes: x(`<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="${R}/officeDocument" Target="word/document.xml"/></Relationships>`) },
    { name: "word/_rels/document.xml.rels", bytes: x(`<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="${R}/styles" Target="styles.xml"/></Relationships>`) },
    { name: "word/styles.xml", bytes: x(`<w:styles xmlns:w="${RC_W}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-US"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="200" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>` +
      `<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/><w:pPr><w:spacing w:after="0" w:line="20" w:lineRule="exact"/></w:pPr><w:rPr><w:rFonts w:ascii="Arial" w:eastAsia="Arial" w:hAnsi="Arial"/><w:sz w:val="2"/></w:rPr></w:style>` +
      `<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:uiPriority w:val="99"/><w:semiHidden/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style></w:styles>`) },
    { name: "word/document.xml", bytes: te.encode(rcDocumentXml(cards)) },
  ];
}
// RC-CORE end
function rcDownload(cards) {
  const blob = new Blob([makeZip(rcDocxEntries(cards))], { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
  const safe = s => s.replace(/[\\/:*?"<>|]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 80) || "recipe";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = cards.length === 1 ? `${safe(cards[0].title)}.docx` : `${t("rc_file")} ${todayISO()}.docx`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60e3);
  toast(t("rc_done").replace("{n}", cards.length));
}
// the dishes' recipes: Syrve's from the server (60 at a time), the Dashboard's new dishes from their own lines
async function rcLoad(R) {
  const out = {}, syrveIds = R.ids.filter(id => !id.startsWith("nd_"));
  for (let i = 0; i < syrveIds.length; i += 60) {
    const r = await api(`/syrve/menu/recipes?ids=${syrveIds.slice(i, i + 60).map(encodeURIComponent).join(",")}`);
    for (const x of r.recipes) out[x.id] = x;
    if (r.recipesError) R.recipesError = r.recipesError;
  }
  const nd = (S.data.newdishes && S.data.newdishes.dishes) || [];
  for (const id of R.ids) {
    const x = id.startsWith("nd_") && nd.find(d => d.id === id);
    if (x) out[id] = { id, name: x.name, lines: x.items.map(i => ({ id: i.id, name: i.name, unit: i.unit, qty: i.q })) };
  }
  const names = await loadData("recipenames").catch(() => DEFAULTS.recipenames());
  if (!names.titles) names.titles = {};
  if (!names.products) names.products = {};
  S.data.recipenames = names;
  R.names = names;
  R.recipes = out;
}
// the preview: the cards as they will be in the file, title and ingredient names editable
function rcDraw(view) {
  const R = S.menu.rc, box = $("#rcPanel", view);
  if (!R || !box) return;
  const head = `<div class="nd-head"><h3>${esc(t("rc_title"))} — ${esc(t("rc_n").replace("{n}", R.ids.length))}</h3><button type="button" class="icon-btn" data-rcclose title="${esc(t("nd_close"))}" aria-label="${esc(t("nd_close"))}">✕</button></div>`;
  const wire = () => $("[data-rcclose]", box).addEventListener("click", () => { S.menu.rc = null; box.closest(".panel").remove(); });
  if (!R.recipes) {
    box.innerHTML = head + (R.error ? `<div class="notice bad">${esc(R.error)}</div>` : `<div class="loading">${esc(t("loading"))}</div>`);
    wire();
    if (!R.loading && !R.error) {
      R.loading = true;
      rcLoad(R).catch(e => { R.error = e.message; }).finally(() => { R.loading = false; if (S.menu.rc === R) rcDraw(view); });
    }
    return;
  }
  const { cards, skipped } = rcCards(R.ids, R.recipes, R.names, R.dishNames);
  const N = R.names;
  box.innerHTML = head + `
    ${R.recipesError ? `<div class="notice bad">${esc(t("recipes_err"))}: ${esc(R.recipesError)}</div>` : ""}
    <div class="rc-top"><span class="muted small">${esc(t("rc_note"))}</span>
      ${cards.length ? `<button type="button" class="btn primary" data-rcgo>⬇ ${esc(t("rc_download"))} (${cards.length})</button>` : ""}</div>
    ${skipped.length ? `<div class="muted small rc-skip">${esc(t("rc_skipped"))}: ${skipped.map(esc).join(", ")}</div>` : ""}
    ${cards.length ? `<div class="rc-grid">${cards.map((c, ci) => `<table class="rc-card p${ci % 4}"><tr class="h"><td colspan="2"><input class="rc-in ${N.titles[c.id] ? "chg" : ""}" data-rt="${esc(c.id)}" value="${esc(c.title)}" placeholder="${esc(c.auto)}" maxlength="80" aria-label="${esc(c.auto)}"></td></tr>
      ${c.lines.map((l, i) => `<tr class="${i % 2 ? "b2" : "b1"}"><td><input class="rc-in ${N.products[l.pid] ? "chg" : ""}" data-rp="${esc(l.pid)}" value="${esc(l.text)}" placeholder="${esc(l.auto)}" maxlength="80" aria-label="${esc(l.auto)}"></td><td class="a">${esc(l.amount)}</td></tr>`).join("")}</table>`).join("")}</div>`
      : `<div class="empty">${esc(t("rc_none"))}</div>`}`;
  wire();
  // typing changes every card with the same ingredient at once; leaving the field saves (empty = the name from Syrve)
  box.oninput = e => {
    const el = e.target;
    if (el.dataset.rt) N.titles[el.dataset.rt] = el.value;
    else if (el.dataset.rp) {
      N.products[el.dataset.rp] = el.value;
      $$(`[data-rp="${CSS.escape(el.dataset.rp)}"]`, box).forEach(o => { if (o !== el) o.value = el.value; });
    }
  };
  box.onchange = e => {
    const el = e.target, map = el.dataset.rt ? N.titles : el.dataset.rp ? N.products : null, key = el.dataset.rt || el.dataset.rp;
    if (!map) return;
    const v = el.value.trim();
    if (!v || v === el.placeholder) delete map[key]; else map[key] = v;
    const sel = el.dataset.rt ? `[data-rt="${CSS.escape(key)}"]` : `[data-rp="${CSS.escape(key)}"]`;
    $$(sel, box).forEach(o => { o.value = map[key] || o.placeholder; o.classList.toggle("chg", !!map[key]); });
    saveData("recipenames");
  };
  $("[data-rcgo]", box)?.addEventListener("click", () => {
    const { cards: now } = rcCards(R.ids, R.recipes, N, R.dishNames);
    if (now.length) rcDownload(now);
  });
}

// ── New dishes: planned in the Menu tab from Syrve's products, kept in the Dashboard only (data "newdishes"),
// never sent to Syrve. { dishes: [{ id, name, group, items: [{ id, name, unit, q, u }], price, dl, at }] }
// Price, cost, margin and food cost are worked out like Syrve's dishes (margin on the price without VAT).
const ND_MARGIN = 65; // the suggested price's margin, %
const ndCost = x => Math.round(x.items.reduce((a, i) => a + n(i.q) * n(i.u), 0) * 10000) / 10000;
const ndMin = c => Math.ceil(Math.round(c * 1.18 * 10000) / 100) / 100; // profit 0: the price without VAT only covers the cost
const ndSuggest = c => Math.ceil(Math.round(c * 1.18 / (1 - ND_MARGIN / 100) * 20000) / 10000) / 2; // rounded up to 0.50 ₾
const ndPrice = x => (x.price === null || x.price === undefined ? ndSuggest(ndCost(x)) : n(x.price));
const ndDl = x => (x.dl === null || x.dl === undefined ? ndPrice(x) + 4 : n(x.dl));
function ndEcon(price, cost) {
  if (!(price > 0)) return { margin: null, food: null };
  const nv = price / 1.18;
  return { margin: Math.round((nv - cost) / nv * 1000) / 10, food: Math.round(cost / price * 10000) / 100 };
}
// a new dish as a Menu table row
function ndRow(x) {
  const cost = ndCost(x), price = ndPrice(x), e = ndEcon(price, cost);
  return { id: x.id, nd: true, name: x.name, group: x.group, price, dl: ndDl(x), cost, margin: e.margin, foodCostPct: e.food, sold: 0, revenue: 0, rank: null };
}
// the Menu table's tick box and Word button for one dish
const rcTick = id => `<label class="rc-chk" title="${esc(t("rc_tick"))}"><input type="checkbox" data-rsel="${esc(id)}" ${S.menu.sel && S.menu.sel.has(id) ? "checked" : ""} aria-label="${esc(t("rc_tick"))}"></label>`;
const rcBtn = id => ` <button type="button" class="rc-dl" data-rdl="${esc(id)}" title="${esc(t("rc_one"))}" aria-label="${esc(t("rc_one"))}">⬇ W</button>`;
const ndRowHtml = d => `<tr class="nd-row ${S.menu.nd && S.menu.nd.id === d.id ? "open" : ""}" data-nd="${esc(d.id)}">
  <td class="r num muted nowrap">${rcTick(d.id)}</td>
  <td><b>${esc(d.name)}</b> <span class="pill nd-pill">${esc(t("nd_tag"))}</span>${d.group ? ` <span class="tag">${esc(d.group)}</span>` : ""}${rcBtn(d.id)}</td>
  <td class="r num muted">—</td><td class="r num muted">—</td>
  <td class="r num">${m2(d.price)}</td><td class="r num nowrap">${d.dl > 0 ? `<span class="dl-txt">${m2(d.dl)}</span>` : "—"}</td>
  <td class="r num">${costCellHtml(d)}</td><td class="r">${marginCellHtml(d)}</td><td class="r num">${foodCellHtml(d)}</td></tr>`;
function ndStart(x, group) {
  if (!x) return { id: null, step: 0, max: 0, name: "", group: group || "", items: [], price: null, dl: null, adding: null };
  return { id: x.id, step: 3, max: 3, name: x.name, group: x.group, items: x.items.map(i => ({ ...i })), price: x.price ?? null, dl: x.dl ?? null, adding: null };
}
// the form, drawn into #ndPanel; ctx = { groups, names: Syrve's dish names (lower case), rerender }
function ndDraw(view, ctx) {
  const M = S.menu, X = M.nd, box = $("#ndPanel", view);
  if (!X || !box) return;
  const steps = ["nd_s_name", "nd_s_group", "nd_s_items", "nd_s_price"];
  const nav = (back, next, nextLabel) => `<div class="nd-nav">${back ? `<button type="button" class="btn" data-go="${X.step - 1}">← ${esc(t("nd_back"))}</button>` : "<span></span>"}
    ${next ? `<button type="button" class="btn primary" data-next>${esc(t(nextLabel || "nd_next"))} →</button>` : ""}</div>`;
  const numIn = (f, i, v, ph = "") => `<input type="number" min="0" step="any" inputmode="decimal" class="tm-in" data-f="${f}" data-i="${i}" value="${v === null || v === undefined ? "" : v}" placeholder="${esc(ph)}">`;
  let body = "";
  if (X.step === 0) {
    body = `<label class="nd-lbl" for="ndName">${esc(t("nd_name"))}</label><input type="text" id="ndName" class="nd-name" maxlength="80" value="${esc(X.name)}" autocomplete="off">
      <div class="nd-hint" id="ndDup"></div><div class="nd-err" id="ndErr"></div>${nav(false, true)}`;
  } else if (X.step === 1) {
    body = `<div class="nd-lbl">${esc(t("nd_s_group"))} — <b>${esc(X.name)}</b></div>
      <div class="nd-chips">${ctx.groups.map(g => `<button type="button" class="btn small ${g === X.group ? "primary" : ""}" data-grp="${esc(g)}">${esc(g)}</button>`).join("")}</div>
      <div class="nd-err" id="ndErr"></div>${nav(true, true)}`;
  } else if (X.step === 2) {
    const A = X.adding;
    body = `<div class="nd-lbl"><b>${esc(X.name)}</b> · ${esc(X.group)}</div>
      <div class="table-wrap"><table class="rcp nd-items"><thead><tr><th>${esc(t("ingredient"))}</th><th class="r">${esc(t("qty"))}</th><th class="r">${esc(t("unit_price"))}</th><th class="r">${esc(t("value"))}</th><th></th></tr></thead>
      <tbody>${X.items.length ? X.items.map((i, k) => `<tr><td>${esc(i.name)}</td><td class="r num nowrap">${numIn("q", k, i.q)} ${esc(i.unit || "")}</td>
        <td class="r num nowrap">${numIn("u", k, i.u, t("tm_noprice"))} ${CURRENCY}</td><td class="r num" data-v="${k}"></td>
        <td class="r"><button type="button" class="icon-btn" data-rmi="${k}" title="${esc(t("tm_remove"))}" aria-label="${esc(t("tm_remove"))}">✕</button></td></tr>`).join("")
        : `<tr><td colspan="5" class="muted">${esc(t("nd_items_empty"))}</td></tr>`}</tbody>
      <tfoot><tr><td colspan="3">${esc(t("total_cost"))}</td><td class="r num" data-ndtotal></td><td></td></tr></tfoot></table></div>
      ${!A ? `<button type="button" class="btn nd-addbtn" data-addi>+ ${esc(t("nd_add"))}</button>`
        : `<div class="nd-add">${A.p ? `<div><b>${esc(A.p.name)}</b>${A.p.type === "PREPARED" ? ` <span class="tag">${esc(t("semi"))}</span>` : ""}</div>
          <div class="nd-add-row"><label>${esc(t("qty"))} <input type="number" min="0" step="any" inputmode="decimal" class="tm-in" id="ndQ" value="${A.q ?? ""}"> ${esc(A.p.unit || "")}</label>
            <label>${esc(t("unit_price"))} <input type="number" min="0" step="any" inputmode="decimal" class="tm-in" id="ndU" value="${A.u ?? ""}" placeholder="${esc(A.loading ? "…" : t("tm_noprice"))}"> ${CURRENCY}</label>
            <b class="num" id="ndAv"></b></div>
          <div class="nd-err" id="ndErr"></div>
          <div class="nd-add-row"><button type="button" class="btn small" data-addcancel>${esc(t("nd_cancel"))}</button><button type="button" class="btn small primary" data-addsave>✓ ${esc(t("nd_save_item"))}</button></div>`
        : `<input type="search" class="tm-search" id="ndSearch" placeholder="${esc(t("nd_search"))}…" autocomplete="off" value="${esc(A.q || "")}">
          <div class="tm-results" id="ndResults"></div><div class="nd-add-row"><button type="button" class="btn small" data-addcancel>${esc(t("nd_cancel"))}</button></div>`}</div>`}
      <div class="nd-err" id="ndErr2"></div>${nav(true, true, "nd_to_price")}`;
  } else {
    const c = ndCost(X);
    body = `<div class="nd-lbl"><b>${esc(X.name)}</b> · ${esc(X.group)} · ${X.items.length} ${esc(t("nd_s_items").toLowerCase())}</div>
      <div class="nd-prices">
        <button type="button" class="nd-pbtn" data-use="${ndMin(c)}" title="${esc(t("nd_use"))}"><span>${esc(t("nd_min"))}</span><b>${m2(ndMin(c))}</b></button>
        <button type="button" class="nd-pbtn good" data-use="${ndSuggest(c)}" title="${esc(t("nd_use"))}"><span>${esc(t("nd_suggest").replace("{m}", ND_MARGIN))}</span><b>${m2(ndSuggest(c))}</b></button></div>
      <div class="nd-add-row nd-inputs"><label>${esc(t("price_vat"))} <input type="number" min="0" step="0.5" inputmode="decimal" class="tm-in tm-big" id="ndP" value="${ndPrice(X)}"> ${CURRENCY}</label>
        <label>${esc(t("delivery"))} <input type="number" min="0" step="0.5" inputmode="decimal" class="tm-in tm-big" id="ndD" value="${X.dl ?? ""}" placeholder="${(ndPrice(X) + 4).toFixed(2)}"> ${CURRENCY} <span class="muted small">${esc(t("nd_dl_hint"))}</span></label></div>
      <div class="dish-kpis nd-kpis" id="ndK"></div>
      <div class="nd-err" id="ndErr"></div>
      <div class="nd-nav"><button type="button" class="btn" data-go="2">← ${esc(t("nd_back"))}</button>
        <span>${X.id ? `<button type="button" class="btn danger-text" data-nddel>${esc(t("nd_delete"))}</button> ` : ""}<button type="button" class="btn primary" data-ndsave>✓ ${esc(t("nd_save"))}</button></span></div>`;
  }
  box.innerHTML = `<div class="nd-head"><h3>${esc(t(X.id ? "nd_edit" : "nd_new"))}</h3><button type="button" class="icon-btn" data-ndclose title="${esc(t("nd_close"))}" aria-label="${esc(t("nd_close"))}">✕</button></div>
    <div class="nd-steps">${steps.map((k, i) => `<button type="button" class="nd-step ${i === X.step ? "on" : i < X.step || i <= X.max ? "ok" : ""}" data-go="${i}" ${i > X.max ? "disabled" : ""}>${i < X.step ? "✓ " : ""}${i + 1}. ${esc(t(k))}</button>`).join("")}</div>
    ${body}<div class="rcp-note">${esc(t("nd_note"))}</div>`;

  const redraw = () => ndDraw(view, ctx);
  const err = (msg, id = "ndErr") => { const el = $("#" + id, box); if (el) el.textContent = msg; };
  // the numbers that follow the inputs, repainted without redrawing (the inputs keep their focus)
  const refresh = () => {
    X.items.forEach((i, k) => { const el = $(`[data-v="${k}"]`, box); if (el) el.innerHTML = i.u === null || i.u === undefined ? `<span class="bad-text">—</span>` : m2(n(i.q) * n(i.u)); });
    const tot = $("[data-ndtotal]", box);
    if (tot) tot.innerHTML = `<b>${m2(ndCost(X))}</b>`;
    const av = $("#ndAv", box);
    if (av && X.adding) av.innerHTML = n(X.adding.q) > 0 && X.adding.u !== null && X.adding.u !== undefined ? "= " + m2(n(X.adding.q) * n(X.adding.u)) : "";
    const kp = $("#ndK", box);
    if (kp) {
      const c = ndCost(X), p = ndPrice(X), e = ndEcon(p, c);
      kp.innerHTML = `<div><b>${m2(p)}</b><span>${esc(t("price"))}</span></div><div><b>${m2(ndDl(X))}</b><span>${esc(t("delivery"))}</span></div>
        <div><b>${m2(c)}</b><span>${esc(t("cost_short"))}</span></div>
        <div><b class="${marginCls(e.margin)}-text">${e.margin !== null ? e.margin.toFixed(1) + "%" : "—"}</b><span>${esc(t("margin"))}</span></div>
        <div><b>${e.food !== null ? e.food.toFixed(2) + "%" : "—"}</b><span>${esc(t("food_cost_pct"))}</span></div>`;
      err(p > 0 && p < ndMin(c) ? t("nd_loss") : "");
      const d = $("#ndD", box);
      if (d) d.placeholder = (p + 4).toFixed(2);
    }
  };
  const go = i => { X.step = i; X.max = Math.max(X.max, i); X.adding = null; redraw(); };
  const check = () => { // may the form go past this step?
    if (X.step === 0 && !X.name.trim()) return err(t("nd_name_req")), false;
    if (X.step === 1 && !X.group) return err(t("nd_group_req")), false;
    if (X.step === 2) {
      if (!X.items.length) return err(t("nd_items_req"), "ndErr2"), false;
      const bad = X.items.find(i => !(n(i.q) > 0)) || X.items.find(i => i.u === null || i.u === undefined);
      if (bad) return err(!(n(bad.q) > 0) ? `${t("nd_qty_req")}: ${bad.name}` : t("nd_price_req").replace("{name}", bad.name), "ndErr2"), false;
    }
    return true;
  };
  $$("[data-go]", box).forEach(b => b.addEventListener("click", () => {
    const i = Number(b.dataset.go);
    if (i > X.step && !check()) return;
    go(i);
  }));
  $("[data-next]", box)?.addEventListener("click", () => { if (check()) go(X.step + 1); });
  $("[data-ndclose]", box).addEventListener("click", () => { M.nd = null; ctx.rerender(); });
  const nm = $("#ndName", box);
  if (nm) {
    const dup = () => { $("#ndDup", box).textContent = ctx.names.has(X.name.trim().toLowerCase()) ? "⚠ " + t("nd_name_dup") : ""; };
    nm.addEventListener("input", () => { X.name = nm.value; err(""); dup(); });
    nm.addEventListener("keydown", e => { if (e.key === "Enter" && check()) go(1); });
    dup();
    nm.focus();
  }
  $$("[data-grp]", box).forEach(b => b.addEventListener("click", () => { X.group = b.dataset.grp; redraw(); }));
  // the ingredients already in: amount and price can be changed in place
  box.oninput = e => {
    const el = e.target;
    if (!el.classList.contains("tm-in")) return;
    const raw = el.value.trim(), v = raw === "" ? null : Number(raw);
    if (v !== null && (!Number.isFinite(v) || v < 0)) return;
    if (el.dataset.f === "q") X.items[el.dataset.i].q = v ?? 0;
    else if (el.dataset.f === "u") X.items[el.dataset.i].u = v;
    else if (el.id === "ndQ") X.adding.q = v;
    else if (el.id === "ndU") X.adding.u = v;
    else if (el.id === "ndP") X.price = v ?? 0;
    else if (el.id === "ndD") X.dl = v;
    err(""); err("", "ndErr2");
    refresh();
  };
  $$("[data-rmi]", box).forEach(b => b.addEventListener("click", () => { X.items.splice(Number(b.dataset.rmi), 1); redraw(); }));
  $("[data-addi]", box)?.addEventListener("click", () => { X.adding = { q: "" }; redraw(); });
  $$("[data-addcancel]", box).forEach(b => b.addEventListener("click", () => { X.adding = null; redraw(); }));
  $("[data-addsave]", box)?.addEventListener("click", () => {
    const A = X.adding;
    if (!(n(A.q) > 0)) return err(t("nd_qty_req"));
    if (A.u === null || A.u === undefined) return err(t("nd_price_req").replace("{name}", A.p.name));
    X.items.push({ id: A.p.id, name: A.p.name, unit: A.p.unit || "", q: n(A.q), u: n(A.u) });
    X.adding = null;
    redraw();
    $("[data-addi]", box)?.focus();
  });
  // search Syrve's goods and semi-finished products; a product without a cached price asks Syrve for it
  const sIn = $("#ndSearch", box), sOut = $("#ndResults", box);
  if (sIn) {
    let timer = 0;
    const search = () => {
      clearTimeout(timer);
      const q = sIn.value.trim();
      X.adding.q = q;
      const my = X.adding.seq = (X.adding.seq || 0) + 1;
      if (q.length < 2) { sOut.innerHTML = ""; return; }
      timer = setTimeout(async () => {
        sOut.innerHTML = `<span class="muted small">${esc(t("loading"))}</span>`;
        let r;
        try { r = await api(`/syrve/menu/products?q=${encodeURIComponent(q)}`); }
        catch (e) { if (X.adding && my === X.adding.seq) sOut.innerHTML = `<span class="bad-text small">${esc(e.message)}</span>`; return; }
        if (!X.adding || my !== X.adding.seq) return;
        sOut.innerHTML = r.products.length ? r.products.map(p => `<button type="button" class="btn small" data-pick="${esc(p.id)}">${esc(p.name)}${p.type === "PREPARED" ? ` <span class="tag">${esc(t("semi"))}</span>` : ""} <span class="muted">${p.cost !== null ? m2(p.cost) + "/" + esc(p.unit || "") : esc(p.unit || "")}</span></button>`).join("")
          : `<span class="muted small">${esc(t("tm_none"))}</span>`;
        $$("[data-pick]", sOut).forEach(b => b.addEventListener("click", async () => {
          const p = r.products.find(x => x.id === b.dataset.pick);
          if (!p || !X.adding) return;
          const A = X.adding;
          A.p = p; A.q = null; A.u = p.cost; A.loading = p.cost === null;
          redraw();
          $("#ndQ", box)?.focus();
          if (p.cost === null) {
            let cost = null;
            try { cost = (await api(`/syrve/menu/price?id=${encodeURIComponent(p.id)}`)).cost; } catch (_) { cost = null; }
            if (X.adding !== A) return;
            A.loading = false;
            if (A.u === null || A.u === undefined) A.u = cost === null || cost === undefined ? null : cost;
            const u = $("#ndU", box);
            if (u) { if (A.u !== null && A.u !== undefined) u.value = A.u; u.placeholder = t("tm_noprice"); }
            refresh();
          }
        }));
      }, 300);
    };
    sIn.addEventListener("input", search);
    sIn.focus();
    if (sIn.value) search();
  }
  $$("[data-use]", box).forEach(b => b.addEventListener("click", () => { X.price = Number(b.dataset.use); const p = $("#ndP", box); p.value = X.price; refresh(); }));
  $("[data-ndsave]", box)?.addEventListener("click", () => {
    const p = ndPrice(X);
    if (!(p > 0)) return err(t("nd_price_bad"));
    const all = S.data.newdishes || (S.data.newdishes = DEFAULTS.newdishes());
    if (!all.dishes) all.dishes = [];
    const rec = { id: X.id || "nd_" + uid(), name: X.name.trim(), group: X.group, items: X.items.map(({ id, name, unit, q, u }) => ({ id, name, unit, q: n(q), u: n(u) })),
      price: p, dl: ndDl(X), at: todayISO() };
    const k = all.dishes.findIndex(d => d.id === rec.id);
    if (k >= 0) all.dishes[k] = rec; else all.dishes.unshift(rec);
    saveData("newdishes");
    M.nd = null;
    ctx.rerender();
  });
  $("[data-nddel]", box)?.addEventListener("click", () => {
    if (!confirmDel()) return;
    const all = S.data.newdishes;
    all.dishes = (all.dishes || []).filter(d => d.id !== X.id);
    saveData("newdishes");
    M.nd = null;
    ctx.rerender();
  });
  refresh();
}

async function renderMenu(view, demo, fresh = false) {
  const range = rangeOf("menu");
  const q = rangeQuery(range);
  if (!S.syrve["menu" + q]) view.innerHTML = demo + `<div class="loading">${esc(t("loading"))}</div>`;
  const r = await loadSyrve("menu", q, fresh);
  const M = S.menu || (S.menu = { q: "", group: "", sort: "sold", soldOnly: false, open: null, view: "tree", opened: new Set() });
  if (!M.dl) M.dl = new Set(); // dishes whose delivery prices are open
  if (!M.sel) M.sel = new Set(); // dishes ticked for the Word recipe file
  const comm = await loadData("delivery").catch(() => DEFAULTS.delivery());
  const newDishes = ((await loadData("newdishes").catch(() => DEFAULTS.newdishes())).dishes || []).map(ndRow);

  const groups = [...new Set(r.dishes.map(d => d.group).filter(Boolean))].sort();
  const query = M.q.toLowerCase();
  const list = [...newDishes, ...r.dishes]
    .filter(d => (!query || d.name.toLowerCase().includes(query)) && (!M.group || d.group === M.group) && (!M.soldOnly || d.sold > 0))
    .sort(M.sort === "revenue" ? (a, b) => b.revenue - a.revenue : M.sort === "margin" ? (a, b) => (b.margin ?? -1e9) - (a.margin ?? -1e9) : () => 0);
  const withRecipe = list.filter(d => d.nd || d.hasRecipe); // what "download all" puts in the Word file
  // the boxes (and the monthly diagram) follow the category, not the search
  const inGroup = r.dishes.filter(d => !M.group || d.group === M.group);
  const sold = inGroup.reduce((a, d) => a + d.sold, 0), revenue = inGroup.reduce((a, d) => a + d.revenue, 0);
  const withMargin = inGroup.filter(d => d.margin !== null && d.revenue > 0);
  const revM = withMargin.reduce((a, d) => a + d.revenue, 0);
  const avgMargin = revM ? withMargin.reduce((a, d) => a + d.margin * d.revenue, 0) / revM : null;
  const best = inGroup.filter(d => d.sold > 0).reduce((b, d) => (!b || d.sold > b.sold || (d.sold === b.sold && d.revenue > b.revenue) ? d : b), null);

  view.innerHTML = demo + head(t("tab_menu"), t("menu_sub"),
    `<div class="range-pick"><button class="btn range-btn" id="rangeBtn" type="button"> ${esc(rangeLabel(range))}</button><div class="rc-pop panel" id="calPop" hidden></div></div>
     <button class="btn" id="ndNew" data-assist="dashboard.menu.new_dish">+ ${esc(t("nd_new"))}</button><button class="btn" id="menuRefresh">${esc(t("refresh"))}</button><button class="btn" id="menuExport" data-assist="dashboard.menu.export">${esc(t("export"))}</button>
     <button class="btn ${M.chart ? "primary" : ""}" id="menuChart" data-assist="dashboard.menu.chart">${esc(t("monthly_chart"))}</button>`) +
    (r.recipesError ? `<div class="notice bad">${esc(t("recipes_err"))}: ${esc(r.recipesError)}</div>` : "") +
    (r.costError ? `<div class="notice bad">${esc(t("cost_err"))}: ${esc(r.costError)}</div>` : "") +
    (r.pricesPending ? `<div class="notice"> ${esc(t("prices_loading").replace("{n}", r.pricesPending))}</div>` : "") +
    `<div class="cards">
      ${card(t("items_sold"), qtyFmt(sold), esc(rangeLabel(range)) + (M.group ? " · " + esc(M.group) : ""), "hero")}
      ${range.from !== range.to ? card(t("avg_items_sold"), r.salesDays ? qtyFmt(Math.round(sold / r.salesDays * 10) / 10) : "—",
        esc(t("avg_per_day").replace("{n}", r.salesDays ?? "—")) + (M.group ? " · " + esc(M.group) : "")) : ""}
      ${card(t("revenue"), money(revenue), M.group ? esc(M.group) : "")}
      ${card(t("avg_margin"), avgMargin === null ? "—" : avgMargin.toFixed(1) + "%", esc(t("margin_novat")))}
      ${card(t("best_seller"), best ? esc(best.name) : "—", best ? `${qtyFmt(best.sold)} · ${money(best.revenue)}` : "")}
    </div>
    ${M.chart ? `<div class="panel" id="menuMonthly"><div class="loading">${esc(t("loading"))}</div></div>` : ""}
    ${M.nd ? `<div class="panel nd-panel" id="ndPanel"></div>` : ""}
    ${M.rc ? `<div class="panel nd-panel"><div id="rcPanel"></div></div>` : ""}
    <div class="panel"><div class="form-row menu-filters">
      <input type="text" id="menuSearch" placeholder="${esc(t("search"))}…" value="${esc(M.q)}">
      <select id="menuGroup"><option value="">${esc(t("all_groups"))}</option>${groups.map(g => `<option ${g === M.group ? "selected" : ""}>${esc(g)}</option>`).join("")}</select>
      <select id="menuSort">${[["sold", "sort_sold"], ["revenue", "sort_revenue"], ["margin", "sort_margin"]].map(([v, k]) => `<option value="${v}" ${v === M.sort ? "selected" : ""}>${esc(t(k))}</option>`).join("")}</select>
      <label class="inline"><input type="checkbox" id="menuSold" ${M.soldOnly ? "checked" : ""}> ${esc(t("only_sold"))}</label>
      <span class="dl-comm" data-assist="dashboard.menu.commission" title="${esc(t("comm_hint"))}">${esc(t("commission"))}:
        ${DL_APPS.map(([k, label]) => `<label>${label} <input type="number" min="0" max="100" step="0.1" data-comm="${k}" value="${esc(String(comm[k] ?? ""))}">%</label>`).join("")}</span>
    </div>
    <div class="rc-bar" data-assist="dashboard.menu.word"><button type="button" class="btn small" id="rcSel">⬇ Word — ${esc(t("rc_sel"))} (<span id="rcSelN">${M.sel.size}</span>)</button>
      <button type="button" class="btn small" id="rcAllBtn">⬇ Word — ${esc(t("rc_all"))} (${withRecipe.length})</button></div>
    ${r.deliveryError ? `<div class="notice bad">${esc(t("delivery_err"))}: ${esc(r.deliveryError)}</div>` : ""}
    <div class="table-wrap"><table class="menu-table">
      <thead><tr><th class="r nowrap"><label class="rc-chk" title="${esc(t("rc_tick_all"))}"><input type="checkbox" id="rcAll" ${withRecipe.length && withRecipe.every(d => M.sel.has(d.id)) ? "checked" : ""} aria-label="${esc(t("rc_tick_all"))}"></label>#</th><th>${esc(t("dish"))}</th><th class="r">${esc(t("sold"))}</th><th class="r">${esc(t("revenue"))}</th><th class="r">${esc(t("price"))}</th><th class="r" title="${esc(t("delivery_hint"))}">${esc(t("delivery"))}</th><th class="r">${esc(t("cost_short"))}</th><th class="r">${esc(t("margin"))}</th><th class="r" title="${esc(t("food_cost_vat"))}">${esc(t("food_cost_pct"))}</th></tr></thead>
      <tbody>${list.length ? list.map(testRow).map(d => d.nd ? ndRowHtml(d) : `<tr class="dish-row ${M.open === d.id ? "open" : ""}" data-id="${esc(d.id)}">
        <td class="r num muted nowrap">${d.hasRecipe ? rcTick(d.id) : ""}${d.rank ?? ""}</td>
        <td><b>${esc(d.name)}</b>${testPill(d)}${d.group ? ` <span class="tag">${esc(d.group)}</span>` : ""}${!d.hasRecipe && d.type === "DISH" ? ` <span class="pill warn">${esc(t("no_recipe"))}</span>` : ""}${d.hasRecipe ? rcBtn(d.id) : ""}</td>
        <td class="r num"><b>${qtyFmt(d.sold)}</b></td><td class="r num">${money(d.revenue)}</td>
        <td class="r num">${d.price ? m2(d.price) : "—"}</td><td class="r num nowrap">${dlCell(d, M.dl.has(d.id))}</td><td class="r num">${costCellHtml(d)}</td>
        <td class="r">${marginCellHtml(d)}</td>
        <td class="r num">${foodCellHtml(d)}</td></tr>
        ${M.dl.has(d.id) && d.delivery ? `<tr class="dl-row"><td colspan="9">${dlApps(d, comm, range)}</td></tr>` : ""}
        ${M.open === d.id ? `<tr class="dish-detail-row"><td colspan="9"><div id="dishDetail" class="dish-detail"><div class="loading">${esc(t("loading"))}</div></div></td></tr>` : ""}`).join("")
      : `<tr><td colspan="9" class="empty">${esc(t("no_dishes"))}</td></tr>`}</tbody>
    </table></div></div>`;

  wireCalendar(view, "menu", () => { M.open = null; M.test = null; renderMenu(view, demo).catch(e => toast(e.message)); });
  $("#menuRefresh", view).addEventListener("click", () => renderMenu(view, demo, true).catch(e => toast(e.message)));
  const rerender = () => renderMenu(view, demo).catch(e => toast(e.message));
  const sEl = $("#menuSearch", view);
  sEl.addEventListener("input", () => { M.q = sEl.value; rerender().then(() => { const x = $("#menuSearch"); x.focus(); x.setSelectionRange(x.value.length, x.value.length); }); });
  $("#menuGroup", view).addEventListener("change", e => { M.group = e.target.value; rerender(); });
  $("#menuSort", view).addEventListener("change", e => { M.sort = e.target.value; rerender(); });
  $("#menuSold", view).addEventListener("change", e => { M.soldOnly = e.target.checked; rerender(); });
  $$("[data-dl]", view).forEach(b => b.addEventListener("click", e => {
    e.stopPropagation(); // the row itself opens the recipe
    const id = b.dataset.dl;
    if (M.dl.has(id)) M.dl.delete(id); else M.dl.add(id);
    rerender();
  }));
  $$("[data-comm]", view).forEach(inp => inp.addEventListener("change", () => {
    const v = inp.value.trim(), x = Number(v);
    comm[inp.dataset.comm] = v === "" || !Number.isFinite(x) || x < 0 || x > 100 ? "" : x;
    S.data.delivery = comm;
    saveData("delivery");
    rerender();
  }));
  $$(".dish-row", view).forEach(tr => tr.addEventListener("click", () => { M.open = M.open === tr.dataset.id ? null : tr.dataset.id; M.opened = new Set(); M.test = null; rerender(); }));
  $("#menuExport", view).addEventListener("click", () => {
    const out = [["#", t("dish"), t("sold"), t("revenue"), t("price"), ...DL_APPS.map(([, l]) => l), t("cost_short"), t("margin") + " %", t("food_cost_pct") + " %"]];
    list.forEach(d => out.push([d.rank ?? "", d.nd ? `${d.name} (${t("nd_tag")})` : d.name, d.sold, d.revenue, d.price ?? "", ...DL_APPS.map(([k]) => (d.nd ? d.dl : d.delivery?.[k]?.price ?? "")), d.cost ?? "", d.margin ?? "", d.foodCostPct ?? ""]));
    exportXlsx(`menu-${range.from}_${range.to}.xlsx`, t("tab_menu"), out);
  });
  $("#menuChart", view).addEventListener("click", () => { M.chart = !M.chart; rerender(); });
  // new dishes: the button starts one, a row of one opens it at its price
  const ndOpen = x => { M.nd = ndStart(x, M.group); M.open = null; M.test = null; rerender().then(() => $("#ndPanel")?.scrollIntoView({ behavior: "smooth", block: "start" })); };
  $("#ndNew", view).addEventListener("click", () => ndOpen(null));
  $$(".nd-row", view).forEach(tr => tr.addEventListener("click", () => {
    const x = (S.data.newdishes?.dishes || []).find(d => d.id === tr.dataset.nd);
    if (x) ndOpen(x);
  }));
  if (M.nd) ndDraw(view, { groups, names: new Set(r.dishes.map(d => d.name.trim().toLowerCase())), rerender });
  // Word recipe cards: one dish, the ticked ones or all the list shows
  const rcOpen = ids => {
    if (!ids.length) return toast(t("rc_tick_first"));
    M.rc = { ids, dishNames: Object.fromEntries(list.map(d => [d.id, d.name])), recipes: null };
    rerender().then(() => $("#rcPanel")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };
  $$(".rc-chk", view).forEach(l => l.addEventListener("click", e => e.stopPropagation())); // ticking doesn't open the dish
  $$("[data-rsel]", view).forEach(c => c.addEventListener("change", () => {
    if (c.checked) M.sel.add(c.dataset.rsel); else M.sel.delete(c.dataset.rsel);
    $("#rcSelN", view).textContent = M.sel.size;
    $("#rcAll", view).checked = withRecipe.length > 0 && withRecipe.every(d => M.sel.has(d.id));
  }));
  $("#rcAll", view).addEventListener("change", e => {
    withRecipe.forEach(d => { if (e.target.checked) M.sel.add(d.id); else M.sel.delete(d.id); });
    $$("[data-rsel]", view).forEach(c => { c.checked = M.sel.has(c.dataset.rsel); });
    $("#rcSelN", view).textContent = M.sel.size;
  });
  $$("[data-rdl]", view).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); rcOpen([b.dataset.rdl]); }));
  // ticked dishes in the table's order (ticked ones a filter hides are kept)
  $("#rcSel", view).addEventListener("click", () => rcOpen([...list.map(d => d.id).filter(id => M.sel.has(id)), ...[...M.sel].filter(id => !list.some(d => d.id === id))]));
  $("#rcAllBtn", view).addEventListener("click", () => rcOpen(withRecipe.map(d => d.id)));
  if (M.rc) rcDraw(view);
  if (M.chart) renderMenuMonthly(view, fresh);
  if (M.open) renderDishDetail(view, M.open, range, fresh);
  // Syrve's cost prices arrive a batch per request: ask again until all are in (or 20 tries)
  clearTimeout(S.menuRetry);
  if (r.pricesPending && !M.test && !M.nd && !M.rc && (S.menuTries = (S.menuTries || 0) + 1) <= 20) { // not while a test is being typed
    S.menuRetry = setTimeout(() => { if (S.tab === "menu") { delete S.syrve["menu" + q]; renderMenu(view, demo).catch(() => {}); } }, 3000);
  } else if (!r.pricesPending) S.menuTries = 0;
}

// Month by month for the chosen category (6 or 12 months, this month included): items sold, revenue,
// average margin (on the cost Syrve booked at the time of sale) or the best seller (its units, name on the bar).
async function renderMenuMonthly(view, fresh = false) {
  const box = $("#menuMonthly", view);
  if (!box) return;
  const M = S.menu, months = M.chartMonths || 6, metric = M.chartMetric || "sold";
  let r;
  try { r = await loadSyrve("menu/monthly", `?months=${months}`, fresh); }
  catch (e) { box.innerHTML = `<div class="notice bad">${esc(e.message)}</div>`; return; }
  if (!box.isConnected) return;

  const by = new Map(r.months.map(m => [m, { sold: 0, revenue: 0, mRev: 0, mCost: 0, dishes: new Map() }]));
  for (const x of r.rows) {
    const b = by.get(x.month);
    if (!b || (M.group && x.group !== M.group)) continue;
    b.sold += x.qty; b.revenue += x.revenue;
    if (x.revenue > 0 && x.cost > 0) { b.mRev += x.revenue; b.mCost += x.cost; } // like the box: only dishes with a cost
    const d = b.dishes.get(x.id) || { name: x.name, qty: 0, revenue: 0 };
    d.qty += x.qty; d.revenue += x.revenue;
    b.dishes.set(x.id, d);
  }
  const points = r.months.map(m => {
    const b = by.get(m), label = monthLabel(m, true), full = monthLabel(m);
    if (metric === "revenue") return { label, value: b.revenue, text: compact(b.revenue), tip: `${full}: ${money(b.revenue)}` };
    if (metric === "margin") {
      const nv = b.mRev / (1 + r.vat), v = nv ? (nv - b.mCost) / nv * 100 : null;
      return { label, value: Math.max(0, v ?? 0), text: v === null ? "—" : v.toFixed(1) + "%", tip: `${full}: ${v === null ? "—" : v.toFixed(1) + "%"}` };
    }
    if (metric === "best") {
      const top = [...b.dishes.values()].sort((a, c) => c.qty - a.qty || c.revenue - a.revenue)[0];
      return top && top.qty > 0
        ? { label, value: top.qty, text: top.name, tip: `${full}: ${top.name} — ${qtyFmt(top.qty)} · ${money(top.revenue)}` }
        : { label, value: 0, text: "—", tip: `${full}: —` };
    }
    return { label, value: b.sold, text: qtyFmt(b.sold), tip: `${full}: ${qtyFmt(b.sold)}` };
  });

  const seg = (attr, opts, cur) => `<div class="seg">${opts.map(([v, k]) => `<button type="button" data-${attr}="${v}" class="${String(cur) === v ? "on" : ""}">${esc(t(k))}</button>`).join("")}</div>`;
  box.innerHTML = `<div class="panel-head"><h3>${esc(t("by_month"))} · ${esc(M.group || t("all_groups"))}</h3>
      <div class="mm-ctl">${seg("metric", [["sold", "items_sold"], ["revenue", "revenue"], ["margin", "avg_margin"], ["best", "best_seller"]], metric)}
        ${seg("months", [["6", "pick_6m"], ["12", "pick_12m"]], months)}</div></div>
    <div class="panel-body">${barChart(points, { height: 240, width: panelWidth(false) })}</div>
    ${metric === "margin" ? `<div class="rcp-note">${esc(t("monthly_margin_note"))}</div>` : ""}`;
  wireChartHover(box);
  $$("[data-metric]", box).forEach(b => b.addEventListener("click", () => { M.chartMetric = b.dataset.metric; renderMenuMonthly(view); }));
  $$("[data-months]", box).forEach(b => b.addEventListener("click", () => { M.chartMonths = Number(b.dataset.months); renderMenuMonthly(view); }));
}

// ── Menu test mode: change a dish's recipe and prices in the browser only (nothing goes to Syrve, nothing is
// saved) and see its cost, margin, food cost and delivery margins change. A line costs Syrve's cost + the change,
// so an untouched line keeps Syrve's exact number; a semi-finished product's amount scales its own recipe.
const r4 = v => Math.round(n(v) * 10000) / 10000;
function testStart(d) {
  const copy = (nodes, parent) => nodes.map((x, i) => {
    const key = parent + "/" + i;
    return { key, id: x.id, name: x.name, unit: x.unit, semi: !!x.semi, q0: n(x.qty), q: n(x.qty), u0: x.unitCost, u: x.unitCost,
      c0: x.cost, removed: false, added: false, children: copy(x.children || [], key) };
  });
  const dl = {};
  for (const [k] of DL_APPS) { const a = d.delivery?.[k]; if (a) dl[k] = a.promo ? a.now : a.price; }
  return { id: d.id, price: d.price, price0: d.price, dl, dl0: { ...dl }, nodes: copy(d.tree.children, ""), added: [], seq: 0,
    base: d.cost !== null && d.cost !== undefined ? n(d.cost) : n(d.tree.cost), res: null };
}
function tmCost(x) {
  if (x.removed) return 0;
  if (x.added) return x.q * n(x.u);
  if (x.semi && x.children.length) {
    if (x.c0 === null) return x.children.reduce((a, c) => a + tmCost(c), 0);
    const r = x.q0 ? x.q / x.q0 : 1;
    return n(x.c0) * r + x.children.reduce((a, c) => a + tmCost(c) - n(c.c0) * r, 0);
  }
  return n(x.c0) + x.q * n(x.u) - x.q0 * n(x.u0);
}
// a semi-finished product's new amount: its ingredients change in proportion
function tmScale(x, q) {
  const fromStart = !(x.q > 0), r = fromStart ? (x.q0 > 0 ? q / x.q0 : 0) : q / x.q;
  const walk = c => { c.q = fromStart ? c.q0 * r : c.q * r; if (c.semi) c.children.forEach(walk); };
  x.children.forEach(walk);
}
const tmChanged = x => x.added || x.removed || Math.abs(x.q - x.q0) > 1e-9 || x.u !== x.u0 || x.children.some(tmChanged);
// the dish with the test numbers (as on the server: margin on the price without VAT, food cost of the price with VAT)
function testResult(T, d) {
  const changed = T.nodes.some(tmChanged) || T.added.length > 0;
  const cost = !changed ? T.base : T.base + T.nodes.reduce((a, x) => a + tmCost(x) - n(x.c0), 0) + T.added.reduce((a, x) => a + tmCost(x), 0);
  const econ = (price, c) => { if (!(price > 0)) return { margin: null, food: null }; const nv = price / 1.18; return { margin: Math.round((nv - c) / nv * 1000) / 10, food: Math.round(c / price * 10000) / 100 }; };
  const now = !changed && T.price === T.price0 ? { margin: d.margin, food: d.foodCostPct } : econ(T.price, cost);
  const delivery = d.delivery ? { ...d.delivery } : d.delivery;
  for (const k of Object.keys(T.dl)) if (T.dl[k] !== T.dl0[k]) delivery[k] = { ...d.delivery[k], price: n(T.dl[k]), now: n(T.dl[k]), promo: 0 };
  return { price: T.price, cost: r4(cost), margin: now.margin, food: now.food, delivery, was: { cost: T.base, margin: d.margin, food: d.foodCostPct } };
}
// a Menu table row with the test numbers while its dish is in test mode
function testRow(d) {
  const T = S.menu && S.menu.test;
  if (!T || T.id !== d.id || !T.res) return d;
  const r = T.res;
  return { ...d, test: true, price: r.price, cost: r.cost, costEstimated: false, costPartial: false, margin: r.margin, foodCostPct: r.food, delivery: r.delivery };
}
const costCellHtml = d => (d.cost !== null ? m2(d.cost) + (d.costEstimated ? "*" : "") + (d.costPartial ? " ⚠" : "") : "—");
const marginCellHtml = d => `<span class="pill ${marginCls(d.margin)}">${d.margin !== null ? d.margin.toFixed(1) + "%" : "—"}</span>`;
const foodCellHtml = d => (d.foodCostPct !== null ? d.foodCostPct.toFixed(2) + "%" : "—");
const testPill = d => (d.test ? ` <span class="pill warn test-pill">${esc(t("tm_tag"))}</span>` : "");
// repaint the dish's table row (and its open delivery row) without redrawing the table
function paintTestRow(view, d, comm, range) {
  const tr = $$(".dish-row", view).find(x => x.dataset.id === d.id);
  if (!tr) return;
  const x = testRow(d), c = tr.cells;
  const pill = $(".test-pill", c[1]);
  if (pill) pill.remove();
  if (x.test) $("b", c[1]).insertAdjacentHTML("afterend", testPill(x));
  c[4].innerHTML = x.price ? m2(x.price) : "—";
  const tmp = document.createElement("div");
  tmp.innerHTML = dlCell(x, false);
  const dt = $(".dl-txt", c[5]), nt = $(".dl-txt", tmp);
  if (dt && nt) dt.innerHTML = nt.innerHTML;
  c[6].innerHTML = costCellHtml(x); c[7].innerHTML = marginCellHtml(x); c[8].innerHTML = foodCellHtml(x);
  const next = tr.nextElementSibling;
  if (next && next.classList.contains("dl-row")) next.cells[0].innerHTML = dlApps(x, comm, range);
}

async function renderDishDetail(view, id, range, fresh) {
  const box = $("#dishDetail", view);
  if (!box) return;
  let d;
  try { d = await loadSyrve("menu/dish", `${rangeQuery(range)}&id=${encodeURIComponent(id)}`, fresh); }
  catch (e) { box.innerHTML = `<div class="notice bad">${esc(e.message)}</div>`; return; }
  const M = S.menu;
  if (M.open !== id) return;
  const comm = await loadData("delivery").catch(() => DEFAULTS.delivery());
  if (M.open !== id) return;
  const unitOf = u => (u ? "/" + esc(u) : "");
  const anyMissing = d.tree.missing || d.flat.some(x => x.missing);
  const star = x => (x.estimated ? "*" : "");

  // semi-finished products start closed (only the recipe's own lines show); a click opens one level
  const semiKeys = (nodes, parent) => nodes.flatMap((x, i) => (x.semi ? [parent + "/" + i, ...semiKeys(x.children || [], parent + "/" + i)] : []));
  const allSemi = semiKeys(d.tree.children, "");
  const treeRows = (nodes, level, parent) => nodes.map((x, i) => {
    const key = parent + "/" + i, open = M.opened.has(key);
    return `<tr class="${x.semi ? "semi" : level ? "child" : ""}"${x.semi ? ` data-toggle="${key}"` : ""}>
      <td style="padding-left:${12 + level * 22}px">${x.semi ? `<button type="button" class="tw" aria-expanded="${open}">${open ? "▾" : "▸"}</button>` : `<span class="tw"></span>`}${esc(x.name)}${x.semi ? ` <span class="tag">${esc(t("semi"))}</span>` : ""}${x.semi && x.priced === "stock" ? ` <span class="muted small">· ${esc(t("stock_priced"))}</span>` : ""}</td>
      <td class="r num">${qtyFmt(x.qty)} ${esc(x.unit)}</td>
      <td class="r num">${x.unitCost !== null ? m2(x.unitCost) + star(x) + unitOf(x.unit) : "—"}</td>
      <td class="r num">${x.cost !== null ? m2(x.cost) + star(x) : `<span class="bad-text">—</span>`}</td></tr>` + (x.semi && open ? treeRows(x.children, level + 1, key) : "");
  }).join("");
  const total = n(d.tree.cost);
  const flatTotal = d.flat.reduce((a, x) => a + n(x.cost), 0);
  const allOpen = () => allSemi.length > 0 && allSemi.every(k => M.opened.has(k));
  const treeHtml = () => (allSemi.length ? `<div class="rcp-tools"><button type="button" class="btn small" data-allsemi>${esc(t(allOpen() ? "semi_close_all" : "semi_open_all"))}</button></div>` : "") + `<table class="rcp"><thead><tr><th>${esc(t("ingredient"))}</th><th class="r">${esc(t("qty"))}</th><th class="r">${esc(t("unit_price"))}</th><th class="r">${esc(t("value"))}</th></tr></thead>
    <tbody>${treeRows(d.tree.children, 0, "")}</tbody><tfoot><tr><td colspan="3">${esc(t("total_cost"))}</td><td class="r num">${m2(total)}</td></tr></tfoot></table>
    <div class="rcp-note">${esc(t("tree_note"))}</div>`;
  const flatHtml = () => `<table class="rcp"><thead><tr><th>${esc(t("raw"))}</th><th class="r">${esc(t("qty"))}</th><th class="r">${esc(t("unit_price"))}</th><th class="r">${esc(t("value"))}</th><th>${esc(t("share"))}</th></tr></thead>
    <tbody>${d.flat.map(x => { const pct = total ? Math.round(n(x.cost) / total * 100) : 0; return `<tr><td>${esc(x.name)}</td><td class="r num">${qtyFmt(x.qty)} ${esc(x.unit)}</td>
      <td class="r num">${x.unitCost !== null ? m2(x.unitCost) + star(x) + unitOf(x.unit) : "—"}</td><td class="r num">${x.missing ? `<span class="bad-text">—</span>` : m2(x.cost) + star(x)}</td>
      <td><span class="share"><i style="width:${pct}%"></i></span><span class="muted small">${pct}%</span></td></tr>`; }).join("")}</tbody>
    <tfoot><tr><td colspan="3">${esc(t("total_cost"))}</td><td class="r num">${m2(flatTotal)}</td><td></td></tr></tfoot></table>
    <div class="rcp-note">${esc(t("flat_note"))}${Math.abs(flatTotal - total) > 0.005 ? "<br>" + esc(t("flat_differs").replace("{a}", m2(flatTotal)).replace("{b}", m2(total))) : ""}</div>`;

  const s = d.sales || {};
  const chart = (range.from === range.to ? (s.byHour || []).map(h => ({ label: pad(h.hour) + ":00", value: h.qty, tip: `${pad(h.hour)}:00 — ${qtyFmt(h.qty)} · ${money(h.revenue)}` }))
    : (() => { const pts = []; for (let day = range.from; day <= range.to; day = shiftDay(day, 1)) { const x = (s.byDay || []).find(v => v.day === day) || { qty: 0, revenue: 0 }; pts.push({ label: dm(day), value: x.qty, tip: `${dmy(day)} — ${qtyFmt(x.qty)} · ${money(x.revenue)}` }); } return pts; })());

  // ── test mode (see testStart): editable recipe, prices and the results, old → new ──
  const T = () => (M.test && M.test.id === d.id ? M.test : null);
  let nodeMap = new Map();
  const tmRows = (nodes, level) => nodes.map(x => {
    nodeMap.set(x.key, x);
    const open = M.opened.has(x.key), pad = `padding-left:${12 + level * 22}px`;
    const name = `${x.semi ? `<button type="button" class="tw" aria-expanded="${open}">${open ? "▾" : "▸"}</button>` : `<span class="tw"></span>`}${esc(x.name)}${x.semi ? ` <span class="tag">${esc(t("semi"))}</span>` : ""}${x.added ? ` <span class="pill neutral">${esc(t("tm_added"))}</span>` : ""}`;
    const cls = x.semi ? "semi" : level ? "child" : "";
    if (x.removed) return `<tr class="${cls} tm-removed"><td style="${pad}">${name}</td><td class="r num">${qtyFmt(x.q0)} ${esc(x.unit)}</td><td></td><td class="r num">${x.c0 !== null ? m2(x.c0) : "—"}</td>
      <td class="r"><button type="button" class="btn small" data-restore="${x.key}">↺ ${esc(t("tm_restore"))}</button></td></tr>`;
    return `<tr class="${cls}"><td style="${pad}"${x.semi ? ` data-toggle="${x.key}"` : ""}>${name}</td>
      <td class="r num nowrap"><input type="number" min="0" step="any" inputmode="decimal" class="tm-in" data-f="q" data-k="${x.key}" value="${r4(x.q)}"> ${esc(x.unit)}</td>
      <td class="r num nowrap">${x.semi ? `<span data-su="${x.key}"></span>` : `<input type="number" min="0" step="any" inputmode="decimal" class="tm-in" data-f="u" data-k="${x.key}" value="${x.u === null || x.u === undefined ? "" : x.u}" placeholder="${esc(t("tm_noprice"))}">`}${unitOf(x.unit)}</td>
      <td class="r num" data-c="${x.key}"></td>
      <td class="r"><button type="button" class="icon-btn" data-rm="${x.key}" title="${esc(t("tm_remove"))}" aria-label="${esc(t("tm_remove"))}">✕</button></td></tr>` + (x.semi && open ? tmRows(x.children, level + 1) : "");
  }).join("");
  const tmTable = () => {
    nodeMap = new Map();
    const X = T();
    return (allSemi.length ? `<div class="rcp-tools"><button type="button" class="btn small" data-allsemi>${esc(t(allOpen() ? "semi_close_all" : "semi_open_all"))}</button></div>` : "") +
      `<table class="rcp tm-table"><thead><tr><th>${esc(t("ingredient"))}</th><th class="r">${esc(t("qty"))}</th><th class="r">${esc(t("unit_price"))}</th><th class="r">${esc(t("value"))}</th><th></th></tr></thead>
      <tbody>${tmRows(X.nodes, 0)}${tmRows(X.added, 0)}
        <tr class="tm-add"><td colspan="5"><input type="search" class="tm-search" placeholder="${esc(t("tm_search"))}…" autocomplete="off"><div class="tm-results"></div></td></tr></tbody>
      <tfoot><tr><td colspan="3">${esc(t("total_cost"))}</td><td class="r num" data-o="total"></td><td></td></tr></tfoot></table>
      <div class="rcp-note">${esc(t("tm_tree_note"))}</div>`;
  };
  const tmKpis = () => `<div class="dish-kpis tm-kpis">
      <div><input type="number" min="0" step="0.5" inputmode="decimal" class="tm-in tm-big" data-f="price" value="${T().price ?? ""}"><span>${esc(t("price_vat"))}</span></div>
      <div data-o="cost"></div><div data-o="margin"></div><div data-o="food"></div></div>`;
  const tmApps = () => {
    const X = T(), apps = DL_APPS.filter(([k]) => k in X.dl);
    return apps.length ? `<div class="tm-apps">${apps.map(([k, label]) => `<div class="tm-app"><div class="dl-name">${label} <span class="muted small">${esc(t("tm_dlprice"))}</span></div>
      <div><input type="number" min="0" step="0.5" inputmode="decimal" class="tm-in" data-f="dl" data-k="${k}" value="${X.dl[k] ?? ""}"> ${CURRENCY}</div><div data-o="dl-${k}"></div></div>`).join("")}</div>` : "";
  };
  const tmDelta = (now, was, kind, goodUp) => {
    if (now === null || was === null || now === undefined || was === undefined) return "";
    const dd = now - was, dec = kind === "p1" ? 1 : 2, fmt = v => (kind === "money" ? m2(v) : v.toFixed(dec) + "%");
    if (Math.abs(dd) < (kind === "p1" ? 0.05 : 0.005)) return `<em class="muted">${esc(t("tm_same"))}</em>`;
    const bad = goodUp ? dd < 0 : dd > 0;
    return `<em class="${bad ? "bad" : "good"}-text">${esc(t("tm_was"))} ${fmt(was)} · ${dd > 0 ? "+" : "−"}${kind === "money" ? m2(Math.abs(dd)) : Math.abs(dd).toFixed(dec) + " " + esc(t("tm_pp"))}</em>`;
  };
  // recalculate and repaint the numbers only (the inputs keep their focus)
  const tmRefresh = () => {
    const X = T();
    if (!X) return;
    const R = X.res = testResult(X, d);
    for (const [key, x] of nodeMap) {
      const c = $(`[data-c="${key}"]`, box);
      if (c) c.innerHTML = !x.semi && (x.u === null || x.u === undefined) && x.c0 === null ? `<span class="bad-text">—</span>` : m2(tmCost(x));
      const su = $(`[data-su="${key}"]`, box);
      if (su) su.textContent = x.q > 0 ? m2(tmCost(x) / x.q) : "—";
      $$(`.tm-in[data-k="${key}"]`, box).forEach(el => {
        if (el.dataset.f === "q" && el !== document.activeElement) el.value = r4(x.q);
        el.classList.toggle("chg", x.added || (el.dataset.f === "q" ? Math.abs(x.q - x.q0) > 1e-9 : x.u !== x.u0));
      });
    }
    const out = (k, html) => { const el = $(`[data-o="${k}"]`, box); if (el) el.innerHTML = html; };
    $('.tm-in[data-f="price"]', box)?.classList.toggle("chg", X.price !== X.price0);
    out("cost", `<b>${m2(R.cost)}</b><span>${esc(t("cost_short"))}</span>${tmDelta(R.cost, R.was.cost, "money", false)}`);
    out("margin", `<b class="${marginCls(R.margin)}-text">${R.margin !== null ? R.margin.toFixed(1) + "%" : "—"}</b><span>${esc(t("margin_novat"))}</span>${tmDelta(R.margin, R.was.margin, "p1", true)}`);
    out("food", `<b>${R.food !== null ? R.food.toFixed(2) + "%" : "—"}</b><span>${esc(t("food_cost_vat"))}</span>${tmDelta(R.food, R.was.food, "p2", false)}`);
    out("total", m2(R.cost));
    for (const k of Object.keys(X.dl)) {
      const now = dlEconomics(n(X.dl[k]), R.cost, comm[k]), was = dlEconomics(n(X.dl0[k]), R.was.cost, comm[k]);
      out("dl-" + k, `${now.c !== null ? `<span class="small muted">${esc(t("after_comm"))} (${now.c}%): ${m2(now.net)}</span>` : `<span class="small muted">${esc(t("comm_missing"))}</span>`}
        <div><span class="pill ${marginCls(now.margin)}">${now.margin !== null ? now.margin.toFixed(1) + "%" : "—"}</span> <span class="small muted">${esc(t("margin"))}</span> ${tmDelta(now.margin, was.margin, "p1", true)}</div>
        <div><b>${now.food !== null ? now.food.toFixed(2) + "%" : "—"}</b> <span class="small muted">Food cost</span> ${tmDelta(now.food, was.food, "p2", false)}</div>`);
      $(`.tm-in[data-f="dl"][data-k="${k}"]`, box)?.classList.toggle("chg", X.dl[k] !== X.dl0[k]);
    }
    paintTestRow(view, d, comm, range);
  };
  const tmWire = () => {
    box.oninput = e => {
      const el = e.target, X = T();
      if (!X || !el.classList.contains("tm-in")) return;
      const raw = el.value.trim(), v = raw === "" ? null : Number(raw);
      if (v !== null && (!Number.isFinite(v) || v < 0)) return;
      const f = el.dataset.f;
      if (f === "price") X.price = v;
      else if (f === "dl") X.dl[el.dataset.k] = v;
      else {
        const x = nodeMap.get(el.dataset.k);
        if (!x) return;
        if (f === "u") x.u = v;
        else { const q = v ?? 0; if (x.semi) tmScale(x, q); x.q = q; }
      }
      tmRefresh();
    };
    $$("[data-rm]", box).forEach(b => b.addEventListener("click", e => {
      e.stopPropagation();
      const X = T(), k = b.dataset.rm;
      if (k.startsWith("a")) X.added = X.added.filter(x => x.key !== k);
      else { const x = nodeMap.get(k); if (x) x.removed = true; }
      draw();
    }));
    $$("[data-restore]", box).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); const x = nodeMap.get(b.dataset.restore); if (x) x.removed = false; draw(); }));
    // add an ingredient: Syrve's goods and semi-finished products with their cost price
    const sIn = $(".tm-search", box), sOut = $(".tm-results", box);
    let timer = 0, seq = 0;
    sIn?.addEventListener("click", e => e.stopPropagation());
    sIn?.addEventListener("input", () => {
      clearTimeout(timer);
      const q = sIn.value.trim();
      if (q.length < 2) { seq++; sOut.innerHTML = ""; return; }
      timer = setTimeout(async () => {
        const my = ++seq;
        sOut.innerHTML = `<span class="muted small">${esc(t("loading"))}</span>`;
        let r;
        try { r = await api(`/syrve/menu/products?q=${encodeURIComponent(q)}`); }
        catch (err) { if (my === seq) sOut.innerHTML = `<span class="bad-text small">${esc(err.message)}</span>`; return; }
        if (my !== seq) return;
        sOut.innerHTML = r.products.length ? r.products.map(p => `<button type="button" class="btn small" data-pick="${esc(p.id)}">${esc(p.name)}${p.type === "PREPARED" ? ` <span class="tag">${esc(t("semi"))}</span>` : ""} <span class="muted">${p.cost !== null ? m2(p.cost) + unitOf(p.unit) : esc(p.unit || "")}</span></button>`).join("")
          : `<span class="muted small">${esc(t("tm_none"))}</span>`;
        $$("[data-pick]", sOut).forEach(b => b.addEventListener("click", async e => {
          e.stopPropagation();
          const p = r.products.find(x => x.id === b.dataset.pick);
          if (!p) return;
          let cost = p.cost;
          if (cost === null) { b.disabled = true; try { cost = (await api(`/syrve/menu/price?id=${encodeURIComponent(p.id)}`)).cost; } catch (_) { cost = null; } }
          const X = T();
          if (!X) return;
          const key = "a" + (++X.seq);
          X.added.push({ key, id: p.id, name: p.name, unit: p.unit, semi: false, added: true, removed: false, q0: 0, q: 0, u0: cost, u: cost, c0: 0, children: [] });
          draw();
          const qi = $(`.tm-in[data-f="q"][data-k="${key}"]`, box);
          if (qi) { qi.focus(); qi.select(); }
        }));
      }, 300);
    });
    tmRefresh();
  };

  const draw = () => {
    box.innerHTML = `<div class="dish-head"><div><h3>${esc(d.name)}</h3>
        <div class="muted small">${esc(t("one_unit"))}${d.unit ? " (" + esc(d.unit) + ")" : ""} · ${esc(t("sold"))}: <b>${qtyFmt(d.sold)}</b>${d.rank ? ` · ${esc(t("rank"))} #${d.rank}` : ""}</div>
        ${T() ? "" : `<div class="seg">${["tree", "flat"].map(v => `<button type="button" data-view="${v}" class="${M.view === v ? "on" : ""}">${esc(t("recipe_" + v))}</button>`).join("")}</div>`}<button type="button" class="btn small tm-toggle ${T() ? "primary" : ""}" data-test>${esc(t(T() ? "tm_off" : "tm_mode"))}</button></div>
      ${T() ? tmKpis() : `<div class="dish-kpis"><div><b>${d.price ? m2(d.price) : "—"}</b><span>${esc(t("price_vat"))}</span></div><div><b>${d.cost !== null ? m2(d.cost) + (d.costEstimated ? "*" : "") : "—"}</b><span>${esc(t("cost_short"))}</span></div>
        <div><b class="${marginCls(d.margin)}-text">${d.margin !== null ? d.margin.toFixed(1) + "%" : "—"}</b><span>${esc(t("margin_novat"))}</span></div><div><b>${d.foodCostPct !== null ? d.foodCostPct.toFixed(2) + "%" : "—"}</b><span>${esc(t("food_cost_vat"))}</span></div></div>`}</div>
      ${T() ? tmApps() + `<div class="notice tm-notice">${esc(t("tm_note"))}</div>` : ""}
      ${anyMissing ? `<div class="notice">${esc(t("missing_price"))}</div>` : ""}
      ${d.tree.estimated || d.flat.some(x => x.estimated) ? `<div class="rcp-note">${esc(t("estimated_note"))}</div>` : ""}
      ${d.tree.children.length || T() ? (T() ? tmTable() : M.view === "flat" ? flatHtml() : treeHtml()) : `<div class="empty">${esc(t("no_recipe"))}</div>`}
      <div class="dish-sales"><h4>${esc(t("sold_when"))} · ${esc(rangeLabel(range))}</h4>
        ${s.error ? `<div class="notice bad">${esc(s.error)}</div>` : chart.some(p => p.value) ? barChart(chart, { height: 170, width: Math.max(320, box.clientWidth - 32) }) : `<div class="empty">${esc(t("no_entries"))}</div>`}</div>`;
    wireChartHover(box);
    $$("[data-view]", box).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); M.view = b.dataset.view; draw(); }));
    $$("[data-toggle]", box).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); const k = b.dataset.toggle; if (M.opened.has(k)) M.opened.delete(k); else M.opened.add(k); draw(); }));
    $$("[data-allsemi]", box).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); M.opened = new Set(allOpen() ? [] : allSemi); draw(); }));
    $$("[data-test]", box).forEach(b => b.addEventListener("click", e => {
      e.stopPropagation();
      M.test = T() ? null : testStart(d); // pressing it again drops every change
      draw();
      if (!M.test) paintTestRow(view, d, comm, range);
    }));
    if (T()) tmWire(); else box.oninput = null;
  };
  draw();
}

// ====================== 5. DEBTS ======================
// rs.ge waybills − our return waybills − BOG / TBC transfers, per supplier (debts.js). A transfer goes to a
// supplier by identification code first, by name only after the CEO confirms. Four subtabs:
// 1 debts per supplier · 2 transfers without a waybill („ვინ არის ეს?“) · 3 problems (recipients that match
// a supplier by name only, suppliers with no transfer at all) · 4 overpayments · 5 card payments (BOG card
// purchases: count for a supplier only after the CEO confirms). Answers go to /debts/decide.
const DEBT_TABS = ["debts", "nowb", "cards", "problems", "over", "exp"];

// A waybill number that opens its products in a row under its table row. `place` keeps the same waybill
// apart when the page shows it twice.
const wbLink = (place, num, amount, label) => `<button type="button" class="wb-link" data-wk="${esc(place)}|${esc(num)}" data-wb="${esc(num)}" data-wa="${esc(amount ?? "")}" aria-expanded="false" title="${esc(t("wb_open"))}">${label || esc(num)}</button>`;
function wbGoodsHtml(g) {
  if (!g.lines.length) return `<div class="muted small">${esc(t("wb_empty"))}</div>`;
  const total = g.lines.reduce((a, l) => a + n(l[4]), 0);
  return `<table class="mini"><thead><tr><th>${esc(t("wb_product"))}</th><th class="r">${esc(t("wb_qty"))}</th><th class="r">${esc(t("wb_price"))}</th><th class="r">${esc(t("wb_sum"))}</th></tr></thead>
    <tbody>${g.lines.map(([name, q, unit, price, sum]) => `<tr><td>${esc(name)}</td><td class="r num nowrap">${qtyFmt(q)} ${esc(unit)}</td><td class="r num nowrap">${money(price)}</td><td class="r num nowrap">${money(sum)}</td></tr>`).join("")}</tbody>
    ${Math.abs(total - n(g.amount)) > 0.01 ? `<tfoot><tr><td colspan="3">${esc(t("wb_diff"))}</td><td class="r num nowrap">${money(total)}</td></tr></tfoot>` : ""}</table>`;
}
function wbClose(btn) {
  const next = btn.closest("tr").parentElement.querySelectorAll(":scope > tr.wb-goods");
  [...next].filter(x => x.dataset.wk === btn.dataset.wk).forEach(x => x.remove());
  btn.setAttribute("aria-expanded", "false");
}
async function wbShow(btn) {
  const tr = btn.closest("tr"), { wb, wa, wk } = btn.dataset, key = wb + "|" + wa;
  const row = document.createElement("tr");
  row.className = "wb-goods"; row.dataset.wk = wk;
  row.innerHTML = `<td colspan="${[...tr.cells].reduce((a, c) => a + c.colSpan, 0)}"><div class="wb-box"><div class="muted small"> ${esc(wb)}</div><div class="wb-in muted small">${esc(t("wb_loading"))}</div></div></td>`;
  tr.after(row);
  btn.setAttribute("aria-expanded", "true");
  const box = $(".wb-in", row);
  try {
    const g = await (S.wbGoods[key] = S.wbGoods[key] || api(`/debts/waybill?n=${encodeURIComponent(wb)}&a=${encodeURIComponent(wa)}`));
    box.className = "wb-in"; box.innerHTML = wbGoodsHtml(g);
  } catch (e) {
    delete S.wbGoods[key]; // the next click asks again
    const nf = e.message === "waybill_not_found";
    box.innerHTML = `<span class="warn-text">⚠ ${esc(t(nf ? "wb_nf" : "wb_err"))}</span>${nf ? "" : ` <span>${esc(e.message)}</span>`} <button type="button" class="btn small">${esc(t("wb_retry"))}</button>`;
    $("button", box).addEventListener("click", () => { wbClose(btn); wbShow(btn); });
  }
}

// a supplier's waybills, transfers and payments outside the bank (subtabs 1, 3 and 4)
function debtDetailHtml(s) {
  const wbRows = s.waybills.map(([num, day, amount, st]) => `<tr class="wb-row"><td class="num">${wbLink("s:" + s.tin, num, amount)}</td><td class="muted">${esc(day)}</td>
    <td class="r num">${money(amount)}</td><td class="muted small">${st === 1 ? "✓ " + esc(t("rs_confirmed")) : ""}</td></tr>`).join("");
  const isCardHow = how => how === "card" || how === "cardauto";
  const bankOf = id => (String(id).startsWith("tbc:") ? "TBC" : "BOG");
  const accShort = acc => (acc ? "…" + String(acc).slice(-4) : "");
  const chip = (id, acc, how) => `<button type="button" class="bank-chip dx-acc" title="${esc(t("show_account"))}" aria-expanded="false">${isCardHow(how) ? " " : " "}${bankOf(id)}</button>
      <div class="acc-full muted small" hidden>${acc ? esc(acc) : esc(t("acc_unknown"))}</div>`;
  const txRows = s.transfers.map(([id, date, amount, who, purpose, how, scope, rk, , wbNum, note, acc]) => `<tr><td class="muted nowrap">${esc(date)}</td><td class="r num nowrap">${money(amount)}</td>
    <td>${isCardHow(how) ? " " : ""}${esc(who)}${chip(id, acc, how)}<div class="muted small clip" title="${esc(purpose)}">${esc(purpose)}</div>
      ${isCardHow(how) ? `<div class="small ${wbNum ? "muted" : "warn-text"}" ${wbNum ? "" : "data-wait"}>${wbNum ? wbLink("t:" + id, wbNum, amount, `${esc(t("cd_wb"))} ${esc(wbNum)}`) : " " + esc(t("cd_wait_wb"))}</div>` : ""}
      ${note ? `<div class="small">${esc(note)}</div>` : ""}</td>
    <td><span class="pill ${how === "code" ? "good" : "neutral"}">${esc(t("how_" + how))}</span>${(how === "card" || how === "dec") && scope === "tx" ? ` <span class="muted small">${esc(t(how === "card" ? "cd_scope_once" : "one_tx"))}</span>` : ""}
      ${how === "dec" || how === "card" ? `<button type="button" class="icon-btn dx-undo" data-rk="${esc(rk)}" data-scope="${esc(scope)}" data-id="${esc(id)}" title="${esc(t("undo"))}">↩</button>` : ""}
      ${how === "cardauto" ? `<button type="button" class="icon-btn dx-noauto" data-rk="${esc(rk)}" data-id="${esc(id)}" title="${esc(t("not_this"))}">✕</button>` : ""}
      ${how === "name" ? `<button type="button" class="icon-btn dx-notthis" data-rk="${esc(rk)}" data-tin="${esc(s.tin)}" title="${esc(t("not_this"))}">✕</button>` : ""}</td></tr>`).join("");
  // the transfers total, account by account (manual payments last)
  const byAcc = new Map();
  for (const x of s.transfers) {
    const k = bankOf(x[0]) + (x[11] ? " " + x[11] : "");
    const a = byAcc.get(k) || { bank: bankOf(x[0]), acc: x[11] || "", sum: 0, n: 0, cards: 0 };
    a.sum += n(x[2]); a.n++; if (isCardHow(x[5])) a.cards++;
    byAcc.set(k, a);
  }
  const accRows = [...byAcc.values()].sort((a, b) => b.sum - a.sum).map(a => `<tr><td> ${a.bank} ${a.acc ? `<span class="muted small">${esc(a.acc)}</span>` : `<span class="muted small">${esc(t("acc_unknown"))}</span>`}${a.cards ? ` <span class="muted small">·  ${a.cards}</span>` : ""}</td>
      <td class="r num">${a.n}</td><td class="r num"><b>${money(a.sum)}</b></td></tr>`).join("") +
    (s.manualList.length ? `<tr><td>${esc(t("manual_paid"))}</td><td class="r num">${s.manualList.length}</td><td class="r num"><b>${money(s.manualList.reduce((a, m) => a + n(m.amount), 0))}</b></td></tr>` : "");
  const mRows = s.manualList.map(m => `<tr><td class="muted">${esc(m.date)}</td><td class="r num">${money(m.amount)}</td>
    <td>${esc(t("manual_paid"))}${m.comment ? `<div class="muted small">${esc(m.comment)}</div>` : ""}</td>
    <td><button type="button" class="icon-btn dx-mdel" data-id="${esc(m.id)}" title="${esc(t("delete"))}">✕</button></td></tr>`).join("");
  return `<div class="debt-detail">
    ${s.debtOk ? `<div class="notice">✓ ${esc(t("debt_ok"))} · ${esc(s.debtOk)} <button type="button" class="btn small dx-debt-off" data-tin="${esc(s.tin)}">${esc(t("undo"))}</button></div>` : ""}
    <div><h4>${esc(t("col_waybills"))} · ${s.waybills.length} · ${money(s.waybills.reduce((a, w) => a + n(w[2]), 0))}</h4>
      <table class="mini"><tbody>${wbRows || `<tr><td class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody></table></div>
    <div><h4>${esc(t("transfers"))} · ${s.transfers.length + s.manualList.length} · <button type="button" class="link-btn dx-acc-sum" aria-expanded="false" title="${esc(t("by_account"))}">${money(s.transfers.reduce((a, x) => a + n(x[2]), 0) + s.manualList.reduce((a, m) => a + n(m.amount), 0))} ▾</button></h4>
      <div class="acc-sum" hidden><table class="mini"><tbody>${accRows}</tbody></table></div>
      <table class="mini"><tbody>${txRows + mRows || `<tr><td class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody></table></div>
  </div>`;
}

// ── Debts → „ხარჯები“: bank, cards and Syrve cash pay-outs (expenses.js) ──
const EX_KINDS = ["transfer", "card", "fee", "cash", "collection", "own", "off"];
const exCounts = x => !x.off && ["transfer", "card", "fee", "cash"].includes(x.kind);
const exShort = acc => (acc && /^GE/i.test(acc) ? "••" + acc.slice(-4) : acc || "");
async function renderExpenses(box, fresh = false) {
  if (!box) return;
  if (!(S.ranges || {}).exp) S.ranges = { ...S.ranges, exp: quickRange("month") };
  const range = rangeOf("exp");
  const E = S.exp || (S.exp = { src: "", kind: "", card: "", q: "" });
  const key = "exp" + rangeQuery(range);
  let r = S.syrve[key];
  if (!r || fresh) {
    if (!r) box.innerHTML = `<div class="loading">${esc(t("loading"))}</div>`;
    r = await api("/expenses" + rangeQuery(range) + (fresh ? "&fresh=1" : ""));
    S.syrve[key] = r;
  }
  const cardName = k => (r.cards || {})[k] || "";
  const all = r.rows;
  const sum = list => list.reduce((a, x) => a + x.amount, 0);
  const counted = all.filter(exCounts);
  const cardKeys = [...new Set(all.filter(x => x.card).map(x => x.card))].sort();
  const q = E.q.toLowerCase();
  const kindOf = x => (x.off ? "off" : x.kind);
  const list = all.filter(x => (!E.src || x.bank === E.src) && (!E.card || x.card === E.card)
    && (E.kind ? kindOf(x) === E.kind : x.kind !== "own")
    && (!q || [x.to, x.toKa, x.tin, x.purpose, x.reason, x.who, x.account, x.card, cardName(x.card)].some(v => String(v || "").toLowerCase().includes(q))));
  const cardsHtml = card(t("ex_total"), money(sum(counted)), `${esc(rangeLabel(range))} · ${esc(t("ex_total_hint"))}`, "hero") +
    card("BOG", money(sum(counted.filter(x => x.bank === "BOG" && x.kind !== "card"))), "") +
    card("TBC", money(sum(counted.filter(x => x.bank === "TBC" && x.kind !== "card"))), "") +
    cardKeys.map(k => card(` ${k}${cardName(k) ? " · " + cardName(k) : ""}`, money(sum(counted.filter(x => x.card === k))),
      `<button type="button" class="btn small ex-cardname" data-card="${esc(k)}">✎ ${esc(t("ex_name"))}</button>`)).join("") +
    card(t("ex_cash"), money(sum(counted.filter(x => x.kind === "cash"))), r.cash.shifts ? esc(t("ex_shifts").replace("{n}", r.cash.shifts)) : "") +
    card(t("ex_fees"), money(sum(counted.filter(x => x.kind === "fee"))), "");
  const apart = [["ex_collection", all.filter(x => x.kind === "collection" && !x.off)], ["ex_own", all.filter(x => x.kind === "own")], ["ex_off", all.filter(x => x.off)]]
    .filter(([, l]) => l.length).map(([k, l]) => `${esc(t(k))}: <b>${money(sum(l))}</b> (${l.length})`).join(" · ");
  const pill = x => `<span class="pill ${x.off ? "neutral" : x.kind === "card" ? "info" : x.kind === "cash" ? "warn" : x.kind === "fee" ? "neutral" : x.kind === "collection" || x.kind === "own" ? "neutral" : ""}">${esc(t("ex_k_" + kindOf(x)))}</span>`;
  const action = x => x.kind === "own" ? "" : x.off
    ? `<button type="button" class="btn small ex-unmark" data-id="${esc(x.id)}" data-rk="${esc(x.offBy === "rk" ? x.rk : "")}">${esc(t("ex_unmark"))}</button><div class="muted small">${esc(t(x.offBy === "rk" ? "ex_by_rk" : "ex_by_id"))}</div>`
    : `<select class="ex-mark" data-id="${esc(x.id)}" data-rk="${esc(x.rk || "")}"><option value="">${esc(t("ex_mark"))}</option><option value="id">${esc(t("ex_mark_id"))}</option>${x.rk ? `<option value="rk">${esc(t("ex_mark_rk"))}</option>` : ""}</select>`;
  box.innerHTML = `
    ${r.cash.error ? `<div class="notice bad">${esc(t("ex_cash_err"))}: ${esc(r.cash.error)}</div>` : ""}
    ${r.cash.pending ? `<div class="notice"> ${esc(t("ex_pending").replace("{n}", r.cash.pending))}</div>` : ""}
    <div class="cards">${cardsHtml}</div>
    ${apart ? `<div class="muted small ex-apart">${esc(t("ex_apart"))}: ${apart}</div>` : ""}
    <div class="panel"><div class="form-row ex-filters">
      <div class="range-pick"><button class="btn range-btn" id="rangeBtn" type="button"> ${esc(rangeLabel(range))}</button><div class="rc-pop panel" id="calPop" hidden></div></div>
      <select id="exSrc"><option value="">${esc(t("ex_all_banks"))}</option>${["BOG", "TBC", "Syrve"].map(v => `<option ${v === E.src ? "selected" : ""}>${v}</option>`).join("")}</select>
      <select id="exKind"><option value="">${esc(t("ex_all_types"))}</option>${EX_KINDS.map(v => `<option value="${v}" ${v === E.kind ? "selected" : ""}>${esc(t("ex_k_" + v))}</option>`).join("")}</select>
      ${cardKeys.length ? `<select id="exCard"><option value="">${esc(t("ex_all_cards"))}</option>${cardKeys.map(k => `<option value="${esc(k)}" ${k === E.card ? "selected" : ""}>${esc(k + (cardName(k) ? " · " + cardName(k) : ""))}</option>`).join("")}</select>` : ""}
      <input type="text" id="exSearch" placeholder="${esc(t("search"))}…" value="${esc(E.q)}">
      <button class="btn" id="exRefresh">${esc(t("refresh"))}</button><button class="btn" id="exExport" data-assist="dashboard.debts.exp.export">${esc(t("export"))}</button>
    </div>
    <div class="table-wrap"><table class="ex-table">
      <thead><tr><th>${esc(t("ex_date"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("ex_to"))}</th><th>${esc(t("ex_type"))}</th><th>${esc(t("ex_source"))}</th><th>${esc(t("ex_acc"))}</th><th></th></tr></thead>
      <tbody>${list.map(x => `<tr class="${exCounts(x) ? "" : "ex-off"}">
        <td class="nowrap num">${dmy(x.date)}${x.time ? ` <span class="muted small">${esc(x.time)}</span>` : ""}${x.kind === "card" && x.booked !== x.date ? `<div class="muted small">${esc(t("ex_purchase"))}</div>` : ""}</td>
        <td class="r num nowrap"><b>${money(x.amount)}</b></td>
        <td><b>${esc(x.toKa || x.to || x.purpose || "—")}</b>${x.toKa && x.to ? ` <span class="muted small">${esc(x.to)}</span>` : ""}
          <div class="muted small clip" title="${esc(x.purpose || "")}">${x.bank === "Syrve" ? esc([x.reason, x.who && t("ex_who") + ": " + x.who, x.counteragent].filter(Boolean).join(" · ")) : esc([x.tin && t("tax_id") + " " + x.tin, (x.toKa || x.to) && x.purpose].filter(Boolean).join(" · "))}</div></td>
        <td class="nowrap">${pill(x)}</td>
        <td class="nowrap">${esc(x.bank)}</td>
        <td class="nowrap small">${x.card ? ` ${esc(x.card)}${cardName(x.card) ? `<div class="muted">${esc(cardName(x.card))}</div>` : ""}` : esc(x.bank === "Syrve" ? (x.shift !== "" ? "#" + x.shift : "") : exShort(x.account))}</td>
        <td class="r nowrap">${action(x)}</td></tr>`).join("") || `<tr><td colspan="7" class="empty">${esc(t("ex_none"))}</td></tr>`}</tbody>
      ${list.length ? `<tfoot><tr><td>${list.length}</td><td class="r num">${money(sum(list.filter(exCounts)))}</td><td colspan="5"></td></tr></tfoot>` : ""}
    </table></div>
    <div class="muted small panel-body">${esc(t("ex_bank_note"))}</div></div>`;

  const again = () => renderExpenses(box).catch(e => toast(e.message));
  wireCalendar(box, "exp", again);
  $("#exSrc", box).addEventListener("change", e => { E.src = e.target.value; again(); });
  $("#exKind", box).addEventListener("change", e => { E.kind = e.target.value; again(); });
  $("#exCard", box)?.addEventListener("change", e => { E.card = e.target.value; again(); });
  const sEl = $("#exSearch", box);
  sEl.addEventListener("input", () => { E.q = sEl.value; again().then(() => { const x = $("#exSearch"); if (x) { x.focus(); x.setSelectionRange(x.value.length, x.value.length); } }); });
  $("#exRefresh", box).addEventListener("click", () => renderExpenses(box, true).catch(e => toast(e.message)));
  const post = async body => {
    try { await api("/expenses", { method: "POST", body }); toast(t("saved")); delete S.syrve[key]; await renderExpenses(box); }
    catch (e) { toast(e.message); }
  };
  $$(".ex-mark", box).forEach(sel => sel.addEventListener("change", () => {
    if (sel.value === "rk") post({ action: "mark", rk: sel.dataset.rk, off: true });
    else if (sel.value === "id") post({ action: "mark", id: sel.dataset.id, off: true });
  }));
  $$(".ex-unmark", box).forEach(b => b.addEventListener("click", () => post(b.dataset.rk ? { action: "mark", rk: b.dataset.rk, off: false } : { action: "mark", id: b.dataset.id, off: false })));
  $$(".ex-cardname", box).forEach(b => b.addEventListener("click", () => {
    const k = b.dataset.card, v = prompt(t("ex_card_name") + " " + k, cardName(k));
    if (v !== null) post({ action: "card", key: k, name: v });
  }));
  $("#exExport", box).addEventListener("click", () => {
    const rows = [[t("ex_date"), t("amount"), t("ex_to"), t("comment"), t("ex_type"), t("ex_source"), t("ex_acc"), t("ex_counted")]];
    list.forEach(x => rows.push([x.date, x.amount, x.toKa || x.to || x.purpose, x.bank === "Syrve" ? [x.reason, x.who].filter(Boolean).join(" · ") : x.purpose,
      t("ex_k_" + kindOf(x)), x.bank, x.card ? x.card + (cardName(x.card) ? " · " + cardName(x.card) : "") : x.account, exCounts(x) ? t("ex_yes") : t("ex_no")]));
    exportXlsx(`expenses-${range.from}_${range.to}.xlsx`, t("dt_exp"), rows);
  });
  // Syrve's closed shifts are read a batch per request: ask again until all are in
  clearTimeout(S.expRetry);
  if (r.cash.pending && (S.expTries = (S.expTries || 0) + 1) <= 20) {
    S.expRetry = setTimeout(() => { if (S.tab === "debts" && S.debtTab === "exp" && document.body.contains(box)) { delete S.syrve[key]; renderExpenses(box).catch(() => {}); } }, 1500);
  } else if (!r.cash.pending) S.expTries = 0;
}

async function renderDebts(view, demo, fresh = false, quiet = false) {
  if (!S.syrve.debts && !quiet) view.innerHTML = demo + `<div class="loading">${esc(t("loading"))}</div>`;
  const r = await loadSyrve("debts", "", fresh);
  const dt = DEBT_TABS.includes(S.debtTab) ? S.debtTab : "debts";
  const T = r.totals || {};
  const NW = r.noWaybill || { open: [], wait: [], other: [], otherTotal: 0 };
  const PR = { name: [], none: [], purpose: [], ...(r.problems || {}) };
  const OV = r.over || [];
  const CD = r.cards || { open: [], other: [], otherTotal: 0, openTotal: 0, paid: 0, paidTotal: 0, waiting: 0 };
  const sups = r.suppliers || [];
  const q = S.debtQuery.toLowerCase();
  const match = (...xs) => !q || xs.some(v => String(v ?? "").toLowerCase().includes(q));
  const wb = r.waybills || {};
  const bank = r.bank || { configured: {}, settings: {} };
  const connected = bank.configured.bog || bank.configured.tbc;
  const lastSync = bank.lastSyncAt ? new Date(bank.lastSyncAt) : null;
  const sellerName = new Map((r.sellers || []).map(s => [s.tin, s.name]));
  // „პრობლემა“ and the yellow texts lead to the cause: „ბარათით“ or „პრობლემები“ with only that supplier's rows
  const supOf = new Map(sups.map(s => [s.tin, s]));
  const F = S.debtFocus && (dt === "cards" || dt === "problems") ? S.debtFocus.tin : "";
  const goAttrs = (tab, tin, sec) => `data-go="${tab}" data-gotin="${esc(tin)}" data-gosec="${sec}"`;
  const goLink = (tab, tin, sec, label, cls = "warn-text") => `<button type="button" class="go-link ${cls}" ${goAttrs(tab, tin, sec)}>${label}</button>`;
  const causeOf = s => s.cards ? ["cards", "cards"] : s.purpose ? ["problems", "purpose"] : s.versions.length ? ["problems", "name"] : ["problems", "none"];

  // notices about the bank and rs.ge
  let notices = "";
  if (!connected) notices += `<div class="notice"> <b>${esc(t("bank_not_connected"))}.</b> ${esc(t("bank_secrets_hint"))}</div>`;
  else if (!bank.settings.historyFrom) notices += `<div class="notice"> ${esc(t("need_start"))}</div>`;
  for (const [src, msg] of Object.entries(bank.errors || {})) {
    const [code, status, detail] = String(msg).split("|");
    const known = ["tbc_test_keys", "tbc_unknown_id", "tbc_bad_keys", "tbc_down"].includes(code);
    notices += known
      ? `<div class="notice bad"><b>TBC:</b> ${esc(t("err_" + code))}${detail ? `<div class="muted small">TBC: ${esc(status)} ${esc(detail)}</div>` : ""}</div>`
      : `<div class="notice bad">${esc(src.toUpperCase())}: ${esc(msg)}</div>`;
  }
  if ((bank.notes || {}).tbc === "tbc_swapped") notices += `<div class="notice">TBC: ${esc(t("note_tbc_swapped"))}</div>`;
  if (wb.configured === false) notices += `<div class="notice bad"> ${esc(t("rsge_not_connected"))}</div>`;
  else if (wb.configured && !wb.from && !(connected && !bank.settings.historyFrom)) notices += `<div class="notice"> ${esc(t("rsge_need_start"))}</div>`;
  if (wb.error) notices += `<div class="notice bad">rs.ge: ${esc(wb.error)}</div>`;
  else if (wb.pending) notices += `<div class="notice"> ${esc(t("rsge_loading").replace("{a}", wb.months).replace("{b}", wb.total))}</div>`;
  if (wb.configured && wb.from && wb.returnsKnown === false) notices += `<div class="notice">${esc(t("rsge_no_returns"))}</div>`;
  notices += `<div id="bankProgress"></div>`;

  const nProblems = PR.name.length + PR.none.length + PR.purpose.length;
  const tabLabel = { debts: `${t("dt_debts")} · ${money(r.total || 0)}`, nowb: `${t("dt_nowb")} · ${NW.open.length}`,
    cards: ` ${t("dt_cards")} · ${CD.open.length}`, problems: `${t("dt_problems")} · ${nProblems}`, over: `${t("dt_over")} · ${OV.length}`, exp: `${t("dt_exp")}` };
  const cards = card(t("total_owed"), money(r.total || 0), esc(t("dv_main_hint")), r.total > 0 ? "hero bad" : "hero") +
    card(t("col_waybills"), money(T.waybillSum || 0), `${T.waybills || 0} ${esc(t("wb_count"))} · ${T.suppliers || 0} ${esc(t("suppliers").toLowerCase())}`) +
    card(t("paid_all"), money((T.paid || 0) + (T.manual || 0)), T.returns ? `${esc(t("returns_col"))} ${money(T.returns)}` : "") +
    card(t("bank"), connected ? "✓" : "—", lastSync ? `${esc(t("last_sync"))} ${pad(lastSync.getHours())}:${pad(lastSync.getMinutes())}` : esc(t("bank_not_connected")));

  const who = x => `<b>${esc(x.name || "—")}</b><div class="muted small">${x.tin ? esc(t("tax_id")) + " " + esc(x.tin) : esc(x.iban || "")}</div>
    <div class="muted small clip" title="${esc(x.purpose || "")}">${esc(x.bank || "")} · ${esc(t("last"))} ${esc(x.last || "")} · ${esc(x.purpose || "")}</div>`;
  // a recipient's transfers; in subtabs 2 and 3 each one can be assigned on its own („ეს გადარიცხვა →“)
  const txList = (x, pickOne = false) => `<table class="mini"><tbody>${x.tx.map(([id, date, amount, purpose]) => `<tr data-id="${esc(id)}" data-rk="${esc(x.rk)}" data-name="${esc(x.name || x.tin || x.iban || "")}" data-count="1"><td class="muted">${esc(date)}</td><td class="r num">${money(amount)}</td><td class="small">${esc(purpose)}</td>
      ${pickOne ? `<td class="r nowrap"><button type="button" class="btn small dt-one">${esc(t("one_pick"))} →</button></td>` : ""}</tr>`).join("")}</tbody></table>
    ${x.count > x.tx.length ? `<div class="muted small">${esc(t("showing_tx").replace("{a}", x.tx.length).replace("{b}", x.count))}</div>` : ""}`;
  const rkAttrs = x => `data-rk="${esc(x.rk)}" data-count="${x.count}" data-name="${esc(x.name || x.tin || x.iban || "")}"`;
  const open = key => S.debtOpen === key;
  let focusBar = "";
  if (F) {
    const s = supOf.get(F) || { tin: F, name: sellerName.get(F) || F, versions: [] };
    const also = [dt !== "cards" && s.cards ? goLink("cards", F, "cards", ` ${esc(t("dt_cards"))} · ${s.cards}`, "") : "",
      dt !== "problems" && s.purpose ? goLink("problems", F, "purpose", `${esc(t("pr_purpose"))} · ${s.purpose}`, "") : "",
      dt !== "problems" && s.versions.length ? goLink("problems", F, "name", `${esc(t("pr_name"))} · ${s.versions.length}`, "") : "",
      dt !== "problems" && s.none ? goLink("problems", F, "none", esc(t("pr_none")), "") : ""].filter(Boolean);
    focusBar = `<div class="debt-focus" id="debtFocus"><span>${esc(t("df_only"))} <b>${esc(s.name)}</b> <span class="muted small">${esc(t("tax_id"))} ${esc(F)}</span></span>
      <button type="button" class="btn small" id="dfAll">${esc(t("df_all"))}</button><button type="button" class="btn small" id="dfBack">← ${esc(t("df_back"))}</button>
      ${also.length ? `<span class="small">${esc(t("df_also"))} ${also.join(" · ")}</span>` : ""}</div>`;
  }
  const noneLeft = `<div class="panel"><div class="panel-body muted">${esc(t("df_empty"))}</div></div>`;
  const supRow = (s, cols, colspan) => `<tr class="pick" data-open="s:${esc(s.tin)}">${cols}</tr>${open("s:" + s.tin) ? `<tr class="sub"><td colspan="${colspan}">${debtDetailHtml(s)}</td></tr>` : ""}`;

  let body = "";
  if (dt === "exp") {
    body = `<div id="expBox"><div class="loading">${esc(t("loading"))}</div></div>`;
  } else if (dt === "debts") {
    const list = sups.filter(s => s.n && match(s.name, s.tin));
    const owedCell = s => s.owed > 0 ? `<b>${money(s.owed)}</b>` : s.owed < 0 ? `<span class="pill neutral">${esc(t("st_over"))}</span> ${money(-s.owed)}` : "—";
    const status = s => [s.none || s.versions.length ? `<button type="button" class="pill warn go" title="${esc(t("df_go"))}" ${goAttrs(causeOf(s)[0], s.tin, causeOf(s)[1])}>⚠ ${esc(t("st_problem"))}</button>` : "",
      s.debtOk ? `<span class="pill neutral">✓ ${esc(t("st_debt_ok"))}</span>` : "",
      s.cardWait ? `<button type="button" class="pill neutral go" title="${esc(t("cd_wait_wb"))}" ${goAttrs("detail", s.tin, "wait")}>  ${s.cardWait}</button>` : ""].join(" ");
    body = `<div class="panel"><div class="table-wrap"><table>
      <thead><tr><th>${esc(t("supplier"))}</th><th class="r">${esc(t("col_waybills"))}</th><th class="r">${esc(t("returns_col"))}</th><th class="r">${esc(t("paid_all"))}</th><th class="r">${esc(t("owed"))}</th><th></th></tr></thead>
      <tbody>${list.map(s => supRow(s, `<td><b>${esc(s.name)}</b><div class="muted small">${esc(t("tax_id"))} ${esc(s.tin)}</div></td>
        <td class="r num">${money(s.amount)}<div class="muted small">${s.n} ${esc(t("wb_count"))}${s.nConfirmed ? ` · ${s.nConfirmed} ${esc(t("rs_confirmed"))}` : ""}</div></td>
        <td class="r num">${s.returns ? money(s.returns) : "—"}</td>
        <td class="r num">${s.paid || s.manual ? money(s.paid + s.manual) : "—"}${s.manual ? `<div class="muted small">${esc(t("manual_paid"))} ${money(s.manual)}</div>` : ""}${s.cardN ? `<div class="muted small" title="${esc(t("cd_incl_hint"))}"> ${esc(t("how_card"))} ${money(s.cardSum)}</div>` : ""}</td>
        <td class="r num nowrap">${owedCell(s)}</td>
        <td class="nowrap">${status(s)} <span class="muted">${open("s:" + s.tin) ? "▴" : "▾"}</span></td>`, 6)).join("")
        || `<tr><td colspan="6" class="empty">${esc(t("no_debts"))}</td></tr>`}</tbody>
      ${list.length ? `<tfoot><tr><td>${esc(t("total_owed"))}</td><td class="r num">${money(T.waybillSum || 0)}</td><td class="r num">${money(T.returns || 0)}</td><td class="r num">${money((T.paid || 0) + (T.manual || 0))}</td><td class="r num">${money(r.total || 0)}</td><td></td></tr></tfoot>` : ""}
    </table></div></div>`;
  } else if (dt === "nowb") {
    const openRows = NW.open.filter(x => match(x.name, x.tin, x.iban, x.purpose));
    const waitRows = NW.wait.filter(x => match(x.name, x.tin, x.iban, x.code));
    const otherRows = NW.other.filter(x => match(x.name, x.tin, x.iban, x.comment, x.purpose));
    const scopeTag = x => x.scope === "tx" ? ` <span class="pill neutral">${esc(t("only_these"))}</span>` : "";
    body = `<div class="panel">
        <div class="panel-head"><h3>${esc(t("nw_open"))} · ${openRows.length}</h3><span class="muted small">${esc(t("nw_open_hint"))}</span></div>
        <div class="table-wrap"><table class="edit review">
          <thead><tr><th>${esc(t("recipient"))}</th><th class="r">${esc(t("transfers"))}</th><th class="r">${esc(t("amount"))}</th><th></th></tr></thead>
          <tbody>${openRows.map(x => `<tr class="pick" data-open="r:${esc(x.rk)}" ${rkAttrs(x)}><td>${who(x)}</td><td class="r num">${x.count}</td>
            <td class="r num nowrap"><b>${money(x.amount)}</b></td>
            <td class="r nowrap rv-actions"><button type="button" class="btn small primary dw-who">${esc(t("who_q"))}</button></td></tr>
            ${open("r:" + x.rk) ? `<tr class="sub"><td colspan="4">${txList(x, true)}</td></tr>` : ""}`).join("")
            || `<tr><td colspan="4" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        </table></div></div>
      <div class="panel">
        <div class="panel-head"><h3> ${esc(t("nw_wait"))} · ${waitRows.length}</h3><span class="muted small">${esc(t("nw_wait_hint"))}</span></div>
        <div class="table-wrap"><table class="edit">
          <tbody>${waitRows.map(x => `<tr ${rkAttrs(x)} data-scope="${esc(x.scope)}" data-to="w:${esc(x.code)}"><td>${who(x)}</td>
            <td>${esc(t("code_ph"))}: <b class="num">${esc(x.code)}</b>${scopeTag(x)}</td><td class="r num">${x.count}</td>
            <td class="r num nowrap"><b>${money(x.amount)}</b></td>
            <td class="r"><button type="button" class="icon-btn dw-undo" title="${esc(t("undo"))}">↩</button></td></tr>`).join("")
            || `<tr><td class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        </table></div></div>
      <div class="panel">
        <div class="panel-head"><h3>${esc(t("cat_other"))} · ${otherRows.length} · ${money(NW.otherTotal || 0)}</h3><span class="muted small">${esc(t("other_hint"))}</span></div>
        <div class="table-wrap"><table class="edit">
          <thead><tr><th>${esc(t("recipient"))}</th><th class="r">${esc(t("transfers"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("comment"))}</th><th></th></tr></thead>
          <tbody>${otherRows.map(x => `<tr ${rkAttrs(x)} data-scope="${esc(x.scope)}" data-to="x" data-comment="${esc(x.comment || "")}"><td>${who(x)}</td>
            <td class="r num">${x.count}</td><td class="r num nowrap"><b>${money(x.amount)}</b></td>
            <td class="small">${esc(x.comment || "")}${scopeTag(x)} <button type="button" class="icon-btn dw-note" title="${esc(t("comment"))}">✎</button></td>
            <td class="r"><button type="button" class="icon-btn dw-undo" title="${esc(t("undo"))}">↩</button></td></tr>`).join("")
            || `<tr><td colspan="5" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        </table></div></div>`;
  } else if (dt === "cards") {
    const openRows = CD.open.filter(c => (!F || c.suggest.some(s => s.tin === F)) && match(c.shop, c.shopKa, c.last4, c.purpose, ...c.suggest.map(s => s.name + " " + s.tin + " " + s.num), ...c.names.map(s => s.name)));
    const otherRows = CD.other.filter(x => match(x.name, x.shopKa, x.comment));
    const gapLabel = g => g ? t("cd_days").replace("{n}", g) : t("cd_same_day");
    const shopCell = c => `<b>${esc(c.shop)}</b>${c.shopKa ? ` <span class="muted">${esc(c.shopKa)}</span>` : ""}
      <div class="muted small">${c.last4 ? `${esc(t("cd_card"))} ••${esc(c.last4)}` : ""}${c.mcc ? ` · MCC ${esc(c.mcc)}` : ""}${c.count > 1 ? ` · ${esc(t("cd_shop_n").replace("{n}", c.count))}` : ""}</div>`;
    const pick = c => `<select class="dc-sup" style="max-width:340px">
        ${c.suggest.length ? "" : `<option value="">${esc(t("cd_pick"))}</option>`}
        ${c.suggest.length ? `<optgroup label="${esc(t("cd_by_amount"))}">${c.suggest.map(s => `<option value="${esc(s.tin)}" ${F && s.tin === F ? "selected" : ""}>${esc(s.name)} · ${esc(t("cd_wb"))} ${esc(s.num)} · ${esc(s.day)} (${esc(gapLabel(s.gap))})</option>`).join("")}</optgroup>` : ""}
        ${c.names.length ? `<optgroup label="${esc(t("cd_by_name"))}">${c.names.map(s => `<option value="${esc(s.tin)}">${esc(s.name)}</option>`).join("")}</optgroup>` : ""}
        <optgroup label="${esc(t("cd_all_sellers"))}">${(r.sellers || []).map(s => `<option value="${esc(s.tin)}">${esc(s.name)} · ${esc(s.tin)}</option>`).join("")}</optgroup>
      </select>${c.suggest.length
        ? c.suggest.map(s => `<div class="muted small"> ${wbLink("c:" + c.id + ":" + s.tin, s.num, s.amount, `${esc(t("cd_wb"))} ${esc(s.num)}`)} · ${esc(s.day)} · ${esc(gapLabel(s.gap))}${c.suggest.length > 1 ? ` · ${esc(s.name)}` : ""}</div>`).join("")
        : `<div class="small warn-text">⚠ ${esc(t("cd_no_wb"))}</div>`}`;
    const scopeTag = x => x.scope === "tx" ? ` <span class="pill neutral">${esc(t("cd_scope_once"))}</span>` : "";
    const waiters = sups.filter(s => s.cardWait);
    body = F && !openRows.length ? noneLeft : `${F ? "" : `<div class="muted small" style="margin:-6px 0 14px">${CD.auto ? ` ${esc(t("how_cardauto"))}: ${CD.auto} · ${money(CD.autoTotal || 0)} · ` : ""}✓ ${esc(t("cd_confirmed"))}: ${CD.paid || 0} · ${money(CD.paidTotal || 0)}${CD.waiting ? ` · <span class="warn-text"> ${esc(t("cd_wait_wb"))}: ${CD.waiting}${waiters.length ? ` (${waiters.map(s => goLink("detail", s.tin, "wait", esc(s.name))).join(", ")})` : ""}</span>` : ""} — ${esc(t("cd_confirmed_hint"))}</div>`}
      <div class="panel">
        <div class="panel-head"><h3> ${esc(t("cd_open"))} · ${openRows.length} · ${money(F ? openRows.reduce((a, c) => a + n(c.amount), 0) : CD.openTotal || 0)}</h3><span class="muted small">${esc(t("cd_open_hint"))}</span></div>
        <div class="table-wrap"><table class="edit review">
          <thead><tr><th>${esc(t("cd_bought"))}</th><th>${esc(t("cd_shop"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("supplier"))}</th><th></th></tr></thead>
          <tbody>${openRows.map(c => `<tr data-id="${esc(c.id)}" data-rk="${esc(c.rk)}" data-name="${esc(c.shop)}" data-count="${c.count}">
            <td class="muted nowrap">${esc(c.buy)}</td><td>${shopCell(c)}</td>
            <td class="r num nowrap"><b>${money(c.amount)}</b></td>
            <td>${pick(c)}</td>
            <td class="r nowrap rv-actions"><button type="button" class="btn small primary dc-ok">✓ ${esc(t("confirm"))}</button>
              <button type="button" class="btn small dc-other">${esc(t("cat_other"))}</button>
              ${c.off ? `<div class="muted small">${esc(t("cd_auto_off"))} <button type="button" class="icon-btn dc-reauto" title="${esc(t("undo"))}">↩</button></div>` : ""}</td></tr>`).join("")
            || `<tr><td colspan="5" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        </table></div></div>
      ${F ? "" : `<div class="panel">
        <div class="panel-head"><h3>${esc(t("cd_other"))} · ${otherRows.length} · ${money(CD.otherTotal || 0)}</h3><span class="muted small">${esc(t("other_hint"))}</span></div>
        <div class="table-wrap"><table class="edit">
          <thead><tr><th>${esc(t("cd_shop"))}</th><th class="r">${esc(t("cd_payments"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("comment"))}</th><th></th></tr></thead>
          <tbody>${otherRows.map(x => `<tr data-rk="${esc(x.rk)}" data-scope="${esc(x.scope)}" data-to="x" data-comment="${esc(x.comment || "")}">
            <td>${shopCell({ shop: x.name, shopKa: x.shopKa, last4: x.last4 })}<div class="muted small">${esc(t("last"))} ${esc(x.last)}</div></td>
            <td class="r num">${x.count}</td><td class="r num nowrap"><b>${money(x.amount)}</b></td>
            <td class="small">${esc(x.comment || "")}${scopeTag(x)} <button type="button" class="icon-btn dw-note" title="${esc(t("comment"))}">✎</button></td>
            <td class="r"><button type="button" class="icon-btn dw-undo" title="${esc(t("undo"))}">↩</button></td></tr>`).join("")
            || `<tr><td colspan="5" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        </table></div></div>`}`;
  } else if (dt === "problems") {
    const nameRows = PR.name.filter(x => (!F || x.versions.some(v => v.tin === F)) && match(x.name, x.tin, x.iban, ...x.versions.map(v => v.name + " " + v.tin)));
    const noneRows = PR.none.filter(s => (!F || s.tin === F) && match(s.name, s.tin));
    const purposeRows = PR.purpose.filter(p => (!F || p.versions.some(v => v.tin === F)) && match(p.name, p.tin, p.iban, p.purpose, ...p.versions.map(v => v.name + " " + v.tin)));
    const vLabel = v => `${v.name} · ${t("tax_id")} ${v.tin} · ${money(v.amount)}`;
    const sel = v => F && v.tin === F ? "selected" : "";
    body = F && !(nameRows.length + purposeRows.length + noneRows.length) ? noneLeft : `${F && !nameRows.length ? "" : `<div class="panel" data-sec="name">
        <div class="panel-head"><h3>⚠ ${esc(t("pr_name"))} · ${nameRows.length}</h3><span class="muted small">${esc(t("pr_name_hint"))}</span></div>
        <div class="table-wrap"><table class="edit review">
          <thead><tr><th>${esc(t("recipient"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("versions"))}</th><th></th></tr></thead>
          <tbody>${nameRows.map(x => `<tr class="pick" data-open="r:${esc(x.rk)}" ${rkAttrs(x)} data-tins="${esc(x.versions.map(v => v.tin).join(","))}"><td>${who(x)}</td>
            <td class="r num nowrap"><b>${money(x.amount)}</b><div class="muted small">${x.count} ${esc(t("tx_n"))}</div></td>
            <td><select class="dp-ver">${x.versions.map(v => `<option value="${esc(v.tin)}" ${sel(v)}>${esc(vLabel(v))}</option>`).join("")}</select></td>
            <td class="r nowrap rv-actions"><button type="button" class="btn small primary dp-ok">${esc(t("confirm"))}</button>
              <button type="button" class="btn small dp-manual">${esc(t("no_version"))}</button>
              <button type="button" class="btn small ghost dp-reject">${esc(t("none_of_these"))}</button></td></tr>
            ${open("r:" + x.rk) ? `<tr class="sub"><td colspan="4">${txList(x, true)}</td></tr>` : ""}`).join("")
            || `<tr><td colspan="4" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        </table></div></div>`}
      ${F && !purposeRows.length ? "" : `<div class="panel" data-sec="purpose">
        <div class="panel-head"><h3>⚠ ${esc(t("pr_purpose"))} · ${purposeRows.length}</h3><span class="muted small">${esc(t("pr_purpose_hint"))}</span></div>
        <div class="table-wrap"><table class="edit review">
          <thead><tr><th>${esc(t("recipient"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("supplier"))}</th><th></th></tr></thead>
          <tbody>${purposeRows.map(p => `<tr data-id="${esc(p.id)}" data-rk="${esc(p.rk)}">
            <td><b>${esc(p.name || p.tin || p.iban)}</b><div class="muted small">${esc(p.date)}${p.tin ? ` · ${esc(t("tax_id"))} ${esc(p.tin)}` : ""}</div>
              <div class="small">„${esc(p.purpose)}“</div></td>
            <td class="r num nowrap"><b>${money(p.amount)}</b></td>
            <td><select class="pp-ver" style="max-width:320px">${p.versions.map(v => `<option value="${esc(v.tin)}" ${sel(v)}>${esc(v.name)} · ${esc(v.tin)}${v.wb ? ` · ${esc(t("cd_wb"))} ${esc(v.wb.num)}` : ""}</option>`).join("")}</select>
              ${p.versions.some(v => v.wb) ? p.versions.filter(v => v.wb).map(v => `<div class="muted small"> ${wbLink("p:" + p.id + ":" + v.tin, v.wb.num, p.amount, `${esc(t("cd_wb"))} ${esc(v.wb.num)}`)} · ${esc(v.wb.day)} · ${esc(v.wb.gap ? t("cd_days").replace("{n}", v.wb.gap) : t("cd_same_day"))}${p.versions.length > 1 ? ` · ${esc(v.name)}` : ""}</div>`).join("")
                : `<div class="small warn-text">⚠ ${esc(t("cd_no_wb"))}</div>`}
              <input type="text" class="pp-note" maxlength="300" placeholder="${esc(t("comment_opt"))}" style="display:block;margin-top:6px;width:100%;max-width:320px"></td>
            <td class="r nowrap rv-actions"><button type="button" class="btn small primary pp-ok">✓ ${esc(t("confirm"))}</button>
              <button type="button" class="btn small ghost pp-no">${esc(t("not_this"))}</button></td></tr>`).join("")
            || `<tr><td colspan="4" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        </table></div></div>`}
      ${F && !noneRows.length ? "" : `<div class="panel" data-sec="none">
        <div class="panel-head"><h3>⚠ ${esc(t("pr_none"))} · ${noneRows.length}</h3><span class="muted small">${esc(t("pr_none_hint"))}</span></div>
        <div class="table-wrap"><table class="edit review">
          <thead><tr><th>${esc(t("supplier"))}</th><th class="r">${esc(t("col_waybills"))}</th><th class="r">${esc(t("owed"))}</th><th></th></tr></thead>
          <tbody>${noneRows.map(s => `<tr class="pick" data-open="s:${esc(s.tin)}" data-tin="${esc(s.tin)}" data-name="${esc(s.name)}"><td><b>${esc(s.name)}</b> <span class="muted">${open("s:" + s.tin) ? "▴" : "▾"}</span><div class="muted small">${esc(t("tax_id"))} ${esc(s.tin)}</div>
              ${s.versions.length ? `<div class="small">${goLink("problems", s.tin, "name", `${esc(t("looks_like"))} ${s.versions.map(v => `${esc(v.name)} (${esc(v.tin || "—")}, ${money(v.amount)})`).join(", ")} — ${esc(t("see_above"))}`, "muted")}</div>` : ""}
              ${s.cards ? `<div class="small">${goLink("cards", s.tin, "cards", ` ${esc(t("cd_none_hint").replace("{n}", s.cards))}`)}</div>` : ""}
              ${s.purpose ? `<div class="small">${goLink("problems", s.tin, "purpose", `${esc(t("pr_purpose_none").replace("{n}", s.purpose))}`)}</div>` : ""}</td>
            <td class="r num">${money(s.amount)}<div class="muted small">${s.n} ${esc(t("wb_count"))}</div></td>
            <td class="r num nowrap"><b>${money(s.owed)}</b></td>
            <td class="r nowrap rv-actions"><button type="button" class="btn small dn-manual">${esc(t("type_manually"))}</button>
              <button type="button" class="btn small primary dn-debt">${esc(t("confirm_debt"))}</button></td></tr>
            ${open("s:" + s.tin) && supOf.has(s.tin) ? `<tr class="sub"><td colspan="4">${debtDetailHtml(supOf.get(s.tin))}</td></tr>` : ""}`).join("")
            || `<tr><td colspan="4" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
        </table></div></div>`}`;
  } else {
    const list = OV.filter(s => match(s.name, s.tin));
    const full = new Map(sups.map(s => [s.tin, s]));
    body = `<div class="muted small" style="margin:-6px 0 14px">${esc(t("over_hint"))}</div>
      <div class="panel"><div class="table-wrap"><table>
      <thead><tr><th>${esc(t("supplier"))}</th><th class="r">${esc(t("col_waybills"))}</th><th class="r">${esc(t("returns_col"))}</th><th class="r">${esc(t("paid_all"))}</th><th class="r">${esc(t("excess"))}</th><th></th></tr></thead>
      <tbody>${list.map(o => supRow(full.get(o.tin) || { ...o, waybills: [], transfers: [], manualList: [] }, `<td><b>${esc(o.name)}</b><div class="muted small">${esc(t("tax_id"))} ${esc(o.tin)}</div></td>
        <td class="r num">${o.n ? money(o.amount) : "—"}${o.n ? `<div class="muted small">${o.n} ${esc(t("wb_count"))}</div>` : ""}</td>
        <td class="r num">${o.returns ? money(o.returns) : "—"}</td><td class="r num">${money(o.paid + o.manual)}</td>
        <td class="r num nowrap"><b>${money(o.excess)}</b></td><td class="muted">${open("s:" + o.tin) ? "▴" : "▾"}</td>`, 6)).join("")
        || `<tr><td colspan="6" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
      ${list.length ? `<tfoot><tr><td colspan="4">${esc(t("excess"))}</td><td class="r num">${money(list.reduce((a, o) => a + o.excess, 0))}</td><td></td></tr></tfoot>` : ""}
    </table></div></div>`;
  }

  const settingsHtml = `<details class="panel bank-settings" ${connected && !bank.settings.historyFrom ? "open" : ""}>
      <summary class="panel-head" data-assist="dashboard.debts.bank_settings"><h3> ${esc(t("bank_settings"))}</h3><span class="muted small">${connected ? `${bank.payments || 0} ${esc(t("payments_loaded"))} · ${bank.skipped || 0} ${esc(t("ignored"))}` : esc(t("bank_not_connected"))}</span></summary>
      <form class="form-row" id="bankForm">
        <label class="w-s">${esc(t("history_from"))}<input type="date" name="historyFrom" value="${esc(bank.settings?.historyFrom || "")}"></label>
        <label class="w-l">${esc(t("bog_accounts"))}<textarea name="bogAccounts" rows="2" placeholder="GE00BG0000000000000000">${esc((bank.settings?.bogAccounts || []).join("\n"))}</textarea></label>
        <button class="btn primary" type="submit">${esc(t("save"))}</button>
      </form>
      <div class="panel-body small muted">
        <div>BOG: ${bank.configured.bog ? "✓" : "—"} · TBC: ${bank.configured.tbc ? "✓ " + esc(t("tbc_auto")) : "—"}</div>
        <div>${esc(t("history_note"))}</div>
      </div>
    </details>`;

  view.innerHTML = demo + head(t("tab_debts"), t("debts_sub"),
    dt === "exp" ? "" : `<input type="text" id="debtSearch" placeholder="${esc(t("search"))}…" value="${esc(S.debtQuery)}"><button class="btn" id="debtRefresh" data-assist="dashboard.debts.refresh">${esc(t("refresh"))}</button><button class="btn" id="debtExport" data-assist="dashboard.debts.export">${esc(t("export"))}</button>`) +
    notices +
    `<div class="seg debt-views">${DEBT_TABS.map(v => `<button type="button" data-dt="${v}" class="${v === dt ? "on" : ""}">${esc(tabLabel[v])}</button>`).join("")}</div>
    ${dt === "exp" ? "" : `<div class="cards">${cards}</div>`}
    ${focusBar}${body}
    ${settingsHtml}`;

  const rerender = () => renderDebts(view, demo, false, true).catch(e => toast(e.message));
  const decide = async body => {
    try { await api("/debts/decide", { method: "POST", body }); toast(t("saved")); S.syrve.debts = null; await renderDebts(view, demo, false, true); }
    catch (e) { toast(e.message); }
  };
  $$("[data-dt]", view).forEach(b => b.addEventListener("click", () => { S.debtTab = b.dataset.dt; store.set("dash_debt_tab", S.debtTab); S.debtOpen = ""; S.debtFocus = null; S.debtWb.clear(); rerender(); }));
  // „პრობლემა“, the yellow texts, „უკან ვალებში“: open the tab where the cause is, with that supplier only, and scroll to it
  const goTo = async (tab, tin, sec) => {
    const q = S.debtFocus ? S.debtFocus.q : S.debtQuery;
    S.debtWb.clear();
    if (tab === "detail") { // the supplier's details: in „ვალები“, or in „ზედმეტი გადახდა“ when it has no waybills
      const s = supOf.get(tin);
      S.debtTab = s && !s.n ? "over" : "debts"; S.debtOpen = "s:" + tin; S.debtFocus = null;
      S.debtQuery = q && s && [s.name, s.tin].some(v => String(v ?? "").toLowerCase().includes(q.toLowerCase())) ? q : "";
    } else { S.debtTab = tab; S.debtOpen = ""; S.debtFocus = { tin, q }; S.debtQuery = ""; }
    store.set("dash_debt_tab", S.debtTab);
    await renderDebts(view, demo, false, true);
    const row = tab === "detail" && $$("tr[data-open]", view).find(x => x.dataset.open === "s:" + tin);
    const wait = row && sec === "wait" && $("[data-wait]", row.nextElementSibling || row);
    const target = wait ? wait.closest("tr") : row || (sec && $(`[data-sec="${sec}"]`, view));
    const to = wait || row || (tab === "problems" && target !== $("[data-sec]", view) && target) || $("#debtFocus", view);
    if (to) to.scrollIntoView({ behavior: "smooth", block: wait ? "center" : "start" });
    if (target) { target.classList.add("go-flash"); setTimeout(() => target.classList.remove("go-flash"), 2200); }
  };
  $$("[data-go]", view).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); goTo(b.dataset.go, b.dataset.gotin, b.dataset.gosec).catch(x => toast(x.message)); }));
  if (F) {
    $("#dfAll", view).addEventListener("click", () => { S.debtFocus = null; S.debtOpen = ""; S.debtWb.clear(); rerender(); });
    $("#dfBack", view).addEventListener("click", () => goTo("detail", F, "").catch(x => toast(x.message)));
  }
  // a waybill opens its products (the whole row in a supplier's list); what was open stays open when the page is drawn again
  $$(".wb-link", view).forEach(b => {
    const toggle = () => { if (S.debtWb.delete(b.dataset.wk)) wbClose(b); else { S.debtWb.add(b.dataset.wk); wbShow(b); } };
    const row = b.closest("tr.wb-row");
    (row || b).addEventListener("click", e => { e.stopPropagation(); toggle(); });
    if (S.debtWb.has(b.dataset.wk)) wbShow(b);
  });
  // a row opens its details; clicks on its buttons, selects and inputs don't
  $$("tr[data-open]", view).forEach(tr => tr.addEventListener("click", e => {
    if (e.target.closest("button, select, input, textarea, .remember")) return;
    S.debtOpen = S.debtOpen === tr.dataset.open ? "" : tr.dataset.open; rerender();
  }));
  // rs.ge months arrive a few per request: ask again until all are in (or 20 tries)
  clearTimeout(S.debtRetry);
  if (wb.pending && (S.debtTries = (S.debtTries || 0) + 1) <= 20) {
    S.debtRetry = setTimeout(() => { if (S.tab === "debts") { S.syrve.debts = null; renderDebts(view, demo, false, true).catch(() => {}); } }, 1500);
  } else if (!wb.pending) S.debtTries = 0;

  if (dt === "exp") { renderExpenses($("#expBox", view), fresh).catch(e => toast(e.message)); return; }
  // search / refresh / export
  const sEl = $("#debtSearch", view);
  sEl.addEventListener("input", () => { S.debtQuery = sEl.value; renderDebts(view, demo).then(() => { const x = $("#debtSearch"); x.focus(); x.setSelectionRange(x.value.length, x.value.length); }); });
  $("#debtRefresh", view).addEventListener("click", () => renderDebts(view, demo, true).catch(e => toast(e.message)));
  $("#debtExport", view).addEventListener("click", () => {
    const out = [[t("dt_" + dt)]];
    if (dt === "debts") {
      out.push([t("supplier"), t("tax_id"), t("wb_count"), t("col_waybills"), t("returns_col"), t("paid_bank"), t("manual_paid"), t("owed")]);
      sups.filter(s => s.n).forEach(s => out.push([s.name, s.tin, s.n, s.amount, s.returns, s.paid, s.manual, s.owed]));
      out.push([t("total_owed"), "", T.waybills || 0, T.waybillSum || 0, T.returns || 0, T.paid || 0, T.manual || 0, r.total || 0]);
    } else if (dt === "nowb") {
      out.push([t("recipient"), t("tax_id"), t("transfers"), t("amount"), t("status"), t("comment")]);
      NW.open.forEach(x => out.push([x.name, x.tin || x.iban, x.count, x.amount, "", x.purpose]));
      NW.wait.forEach(x => out.push([x.name, x.tin || x.iban, x.count, x.amount, t("nw_wait") + " " + x.code, ""]));
      NW.other.forEach(x => out.push([x.name, x.tin || x.iban, x.count, x.amount, t("cat_other"), x.comment || ""]));
    } else if (dt === "cards") {
      out.push([t("cd_bought"), t("cd_shop"), t("cd_card"), t("amount"), t("status"), t("supplier"), t("comment")]);
      CD.open.forEach(c => out.push([c.buy, c.shop + (c.shopKa ? " / " + c.shopKa : ""), c.last4, c.amount, t("cd_open"),
        c.suggest.map(s => `${s.name} (${s.tin}) ${s.num} ${s.day}`).join("; "), ""]));
      CD.other.forEach(x => x.tx.forEach(([, day, amount]) => out.push([day, x.name + (x.shopKa ? " / " + x.shopKa : ""), x.last4, amount, t("cat_other"), "", x.comment || ""])));
      sups.forEach(s => s.transfers.filter(tr => tr[5] === "card" || tr[5] === "cardauto").forEach(tr => out.push([tr[1], tr[3], tr[8], tr[2], t(tr[5] === "card" ? "cd_confirmed" : "how_cardauto"), `${s.name} (${s.tin})`, tr[9] ? t("cd_wb") + " " + tr[9] : t("cd_wait_wb")])));
    } else if (dt === "problems") {
      out.push([t("pr_name")], [t("recipient"), t("tax_id"), t("transfers"), t("amount"), t("versions")]);
      PR.name.forEach(x => out.push([x.name, x.tin || x.iban, x.count, x.amount, x.versions.map(v => `${v.name} (${v.tin})`).join(", ")]));
      out.push([], [t("pr_purpose")], [t("recipient"), t("tax_id"), t("cd_bought"), t("amount"), t("purpose"), t("versions")]);
      PR.purpose.forEach(p => out.push([p.name, p.tin || p.iban, p.date, p.amount, p.purpose, p.versions.map(v => `${v.name} (${v.tin})`).join(", ")]));
      out.push([], [t("pr_none")], [t("supplier"), t("tax_id"), t("wb_count"), t("col_waybills"), t("owed")]);
      PR.none.forEach(s => out.push([s.name, s.tin, s.n, s.amount, s.owed]));
    } else {
      out.push([t("supplier"), t("tax_id"), t("col_waybills"), t("returns_col"), t("paid_all"), t("excess")]);
      OV.forEach(o => out.push([o.name, o.tin, o.amount, o.returns, o.paid + o.manual, o.excess]));
    }
    exportXlsx(`debts-${dt}-${todayISO()}.xlsx`, t("tab_debts"), out);
  });

  // details: undo a decision, delete a payment outside the bank, undo "the debt is right"
  $$(".dx-undo", view).forEach(b => b.addEventListener("click", () =>
    decide(b.dataset.scope === "tx" ? { kind: "undo", ids: [b.dataset.id] } : { kind: "undo", rk: b.dataset.rk, scope: "rcp" })));
  $$(".dx-mdel", view).forEach(b => b.addEventListener("click", () => { if (confirmDel()) decide({ kind: "manualDel", id: b.dataset.id }); }));
  // a transfer's bank chip shows its account; the transfers total shows the sums account by account
  $$(".dx-acc, .dx-acc-sum", view).forEach(b => b.addEventListener("click", e => {
    e.stopPropagation();
    const box = b.classList.contains("dx-acc") ? b.nextElementSibling : b.closest("h4").nextElementSibling;
    box.hidden = !box.hidden;
    b.setAttribute("aria-expanded", String(!box.hidden));
  }));
  $$(".dx-debt-off", view).forEach(b => b.addEventListener("click", () => decide({ kind: "debt", tin: b.dataset.tin, on: false })));
  // an automatic exact-name match that is wrong: "not this supplier" (its transfers go to subtab 2)
  $$(".dx-notthis", view).forEach(b => b.addEventListener("click", () => decide({ kind: "reject", rk: b.dataset.rk, tins: [b.dataset.tin] })));

  // "only these N transfers" or this recipient always (future transfers too)
  const askScope = (cell, tr, to, comment, back) => {
    cell.innerHTML = `<div class="remember"><div class="q">${esc(t("scope_q").replace("{name}", tr.dataset.name))}</div>
      <button type="button" class="btn small primary sc-all">${esc(t("scope_all"))}</button>
      <button type="button" class="btn small sc-once">${esc(t("scope_once").replace("{n}", tr.dataset.count))}</button>
      <button type="button" class="btn small ghost rm-cancel">✕</button></div>`;
    $(".sc-all", cell).addEventListener("click", () => decide({ kind: "assign", rk: tr.dataset.rk, to, comment }));
    $(".sc-once", cell).addEventListener("click", () => decide({ kind: "assign", rk: tr.dataset.rk, to, comment, once: true }));
    $(".rm-cancel", cell).addEventListener("click", back);
  };
  const commentStep = (cell, title, next, back, value = "") => {
    cell.innerHTML = `<div class="remember"><div class="q">${esc(title)}</div>
      <textarea class="x-note" rows="2" maxlength="300" placeholder="${esc(t("comment_ph"))}">${esc(value)}</textarea>
      <button type="button" class="btn small primary x-ok">${esc(t("save"))}</button>
      <button type="button" class="btn small ghost rm-cancel">✕</button></div>`;
    $(".x-note", cell).focus();
    $(".x-ok", cell).addEventListener("click", () => next($(".x-note", cell).value.trim()));
    $(".rm-cancel", cell).addEventListener("click", back);
  };
  // a typed identification code: a supplier with waybills → it counts; no waybill yet → being created, or never (other expense)
  const codeStep = (cell, tr, back) => {
    cell.innerHTML = `<div class="remember"><div class="q">${esc(t("code_q"))}</div>
      <input type="text" class="x-code" inputmode="numeric" maxlength="20" placeholder="${esc(t("code_ph"))}">
      <button type="button" class="btn small primary x-ok">${esc(t("code_next"))}</button>
      <button type="button" class="btn small ghost rm-cancel">✕</button></div>`;
    const inp = $(".x-code", cell);
    inp.focus();
    $(".rm-cancel", cell).addEventListener("click", back);
    $(".x-ok", cell).addEventListener("click", () => {
      const code = inp.value.replace(/\s+/g, "");
      if (!/^[0-9A-Za-z]{2,20}$/.test(code)) { toast(t("code_ph")); return; }
      if (sellerName.has(code)) return askScope(cell, tr, "s:" + code, "", back);
      cell.innerHTML = `<div class="remember"><div class="q">${esc(t("code_unknown").replace("{code}", code))}</div>
        <button type="button" class="btn small primary cu-wait">${esc(t("opt_wait"))}</button>
        <button type="button" class="btn small cu-never">${esc(t("opt_never"))}</button>
        <button type="button" class="btn small ghost rm-cancel">✕</button></div>`;
      $(".cu-wait", cell).addEventListener("click", () => askScope(cell, tr, "w:" + code, "", back));
      $(".cu-never", cell).addEventListener("click", () => commentStep(cell, t("cat_other"), c => askScope(cell, tr, "x", c, back), back));
      $(".rm-cancel", cell).addEventListener("click", back);
    });
  };

  // subtab 2: „ვინ არის ეს?“ → find waybills (type the code) / there is no waybill (other expense + comment)
  $$(".dw-who", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr"), cell = b.parentElement;
    const back = rerender;
    cell.innerHTML = `<div class="remember"><div class="q">${esc(t("who_q"))}</div>
      <button type="button" class="btn small primary wq-find">${esc(t("opt_find"))}</button>
      <button type="button" class="btn small wq-none">${esc(t("opt_none"))}</button>
      <button type="button" class="btn small ghost rm-cancel">✕</button></div>`;
    $(".wq-find", cell).addEventListener("click", () => codeStep(cell, tr, back));
    $(".wq-none", cell).addEventListener("click", () => commentStep(cell, t("cat_other"), c => askScope(cell, tr, "x", c, back), back));
    $(".rm-cancel", cell).addEventListener("click", back);
  }));
  $$(".dw-undo", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr");
    decide({ kind: "undo", rk: tr.dataset.rk, scope: tr.dataset.scope, to: tr.dataset.to });
  }));
  $$(".dw-note", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr"), cell = b.parentElement;
    commentStep(cell, t("comment"), c => decide({ kind: "comment", rk: tr.dataset.rk, scope: tr.dataset.scope, comment: c }), rerender, tr.dataset.comment);
  }));

  // subtab „ბარათით“: confirm the chosen supplier, or other expense (+ comment); then this shop always or only this payment
  const cardScope = (cell, tr, to, comment) => {
    cell.innerHTML = `<div class="remember"><div class="q">${esc(t("cd_scope_q").replace("{name}", tr.dataset.name))}</div>
      <button type="button" class="btn small primary sc-all">${esc(t("cd_scope_all"))}${Number(tr.dataset.count) > 1 ? ` · ${esc(tr.dataset.count)}` : ""}</button>
      <button type="button" class="btn small sc-once">${esc(t("cd_scope_once"))}</button>
      <button type="button" class="btn small ghost rm-cancel">✕</button></div>`;
    $(".sc-all", cell).addEventListener("click", () => decide({ kind: "assign", rk: tr.dataset.rk, to, comment }));
    $(".sc-once", cell).addEventListener("click", () => decide({ kind: "assign", rk: tr.dataset.rk, to, comment, id: tr.dataset.id }));
    $(".rm-cancel", cell).addEventListener("click", rerender);
  };
  $$(".dc-ok", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr"), tin = $(".dc-sup", tr).value;
    if (!tin) { toast(t("cd_pick_need")); return; }
    cardScope(b.parentElement, tr, "s:" + tin, "");
  }));
  $$(".dc-other", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr"), cell = b.parentElement;
    commentStep(cell, t("cat_other"), c => cardScope(cell, tr, "x", c), rerender);
  }));
  $$(".dc-reauto", view).forEach(b => b.addEventListener("click", () => decide({ kind: "undo", ids: [b.closest("tr").dataset.id] })));
  // an automatic card match that is wrong for this payment → back to „ბარათით“
  $$(".dx-noauto", view).forEach(b => b.addEventListener("click", () => decide({ kind: "noauto", id: b.dataset.id, rk: b.dataset.rk })));

  // one transfer from a recipient's list → a supplier or other expense, with an optional comment
  $$(".dt-one", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr"), cell = b.parentElement;
    cell.innerHTML = `<div class="remember"><div class="q">${esc(t("one_q"))}</div>
      <select class="o-to" style="max-width:300px"><option value="">${esc(t("cd_pick"))}</option><option value="x">${esc(t("cat_other"))}</option>
        <optgroup label="${esc(t("cd_all_sellers"))}">${(r.sellers || []).map(s => `<option value="s:${esc(s.tin)}">${esc(s.name)} · ${esc(s.tin)}</option>`).join("")}</optgroup></select>
      <input type="text" class="o-note" maxlength="300" placeholder="${esc(t("comment_opt"))}">
      <button type="button" class="btn small primary x-ok">${esc(t("save"))}</button>
      <button type="button" class="btn small ghost rm-cancel">✕</button></div>`;
    $(".rm-cancel", cell).addEventListener("click", rerender);
    $(".x-ok", cell).addEventListener("click", () => {
      const to = $(".o-to", cell).value;
      if (!to) { toast(t("cd_pick_need")); return; }
      decide({ kind: "assign", rk: tr.dataset.rk, id: tr.dataset.id, to, comment: $(".o-note", cell).value.trim() });
    });
  }));
  // subtab 3, the purpose names a supplier: confirm (one transfer, optional comment) / not this
  $$(".pp-ok", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr");
    decide({ kind: "assign", rk: tr.dataset.rk, id: tr.dataset.id, to: "s:" + $(".pp-ver", tr).value, comment: $(".pp-note", tr).value.trim() });
  }));
  $$(".pp-no", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr");
    decide({ kind: "noauto", id: tr.dataset.id, rk: tr.dataset.rk });
  }));

  // subtab 3, name matches: pick a version / no version → type the code / none of these (→ subtab 2)
  $$(".dp-ok", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr");
    askScope(b.parentElement, tr, "s:" + $(".dp-ver", tr).value, "", rerender);
  }));
  $$(".dp-manual", view).forEach(b => b.addEventListener("click", () => codeStep(b.parentElement, b.closest("tr"), rerender)));
  $$(".dp-reject", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr");
    decide({ kind: "reject", rk: tr.dataset.rk, tins: tr.dataset.tins.split(",").filter(Boolean) });
  }));
  // subtab 3, no transfer at all: type it (a recipient code and/or a payment outside the bank) / confirm the debt
  $$(".dn-manual", view).forEach(b => b.addEventListener("click", () => {
    const tr = b.closest("tr"), cell = b.parentElement;
    cell.innerHTML = `<div class="remember"><div class="q">${esc(t("type_manually"))} · ${esc(tr.dataset.name)}</div>
      <label class="tiny">${esc(t("manual_code"))}</label><input type="text" class="m-code" inputmode="numeric" maxlength="20" placeholder="${esc(t("code_ph"))}">
      <label class="tiny">${esc(t("manual_pay"))}</label>
      <input type="number" class="m-amount" min="0" step="0.01" placeholder="${esc(t("amount"))}">
      <input type="date" class="m-date" value="${todayISO()}">
      <textarea class="m-note" rows="2" maxlength="300" placeholder="${esc(t("comment_ph"))}"></textarea>
      <button type="button" class="btn small primary x-ok">${esc(t("save"))}</button>
      <button type="button" class="btn small ghost rm-cancel">✕</button></div>`;
    $(".m-code", cell).focus();
    $(".rm-cancel", cell).addEventListener("click", rerender);
    $(".x-ok", cell).addEventListener("click", () => {
      const code = $(".m-code", cell).value.replace(/\s+/g, ""), amount = $(".m-amount", cell).value;
      if (!code && !(Number(amount) > 0)) { toast(t("manual_need")); return; }
      decide({ kind: "manual", tin: tr.dataset.tin, code, amount, date: $(".m-date", cell).value, comment: $(".m-note", cell).value.trim() });
    });
  }));
  $$(".dn-debt", view).forEach(b => b.addEventListener("click", () => decide({ kind: "debt", tin: b.closest("tr").dataset.tin, on: true })));

  // bank settings
  $("#bankForm", view).addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = new FormData(ev.target);
    try {
      await api("/bank/settings", { method: "PUT", body: { historyFrom: f.get("historyFrom"), bogAccounts: String(f.get("bogAccounts") || "") } });
      toast(t("saved")); S.syrve.debts = null; await renderDebts(view, demo, false, true);
    } catch (e) { toast(e.message); }
  });

  // first time / new start date: load the bank history in steps, then recalculate
  const behind = connected && bank.settings.historyFrom && !Object.keys(bank.errors || {}).length && (() => {
    const need = [...(bank.configured.tbc ? ["tbc"] : []), ...(bank.configured.bog ? (bank.settings.bogAccounts || []).map(i => "bog:" + i) : [])];
    const recent = new Date(Date.now() - 6 * 86400000).toISOString().slice(0, 10);
    return need.some(k => !(bank.cursors || {})[k] || bank.cursors[k] < recent);
  })();
  // The server syncs the bank every 15 minutes. The page only helps when that is clearly behind
  // (first load of a history, or no sync for 30 minutes) — and at most once every 10 minutes.
  const stale = connected && bank.settings.historyFrom && (!bank.lastSyncAt || Date.now() - Date.parse(bank.lastSyncAt) > 30 * 60 * 1000);
  const recentlyTried = S.bankAutoAt && Date.now() - S.bankAutoAt < 10 * 60 * 1000;
  if ((behind || stale) && !S.bankSyncing && !recentlyTried && !DEMO) { S.bankAutoAt = Date.now(); loadBankHistory(view, demo); }
}

async function loadBankHistory(view, demo) {
  S.bankSyncing = true;
  const show = msg => { const el = $("#bankProgress"); if (el) el.innerHTML = `<div class="notice"> ${esc(msg)}</div>`; };
  try {
    for (let i = 0; i < 200; i++) {
      const r = await api("/bank/sync", { method: "POST", body: {} });
      const at = (r.behind || []).map(b => `${b.source.replace("bog:", "BOG ")} → ${b.at || ""}`).join(" · ");
      show(`${t("loading_history")} ${at}`);
      if (r.done) break;
    }
  } catch (e) { toast(e.message); }
  S.bankSyncing = false;
  S.syrve.debts = null;
  // refresh in place — the page stays visible instead of flashing "loading…"
  if (S.tab === "debts") renderDebts(view, demo, false, true).catch(() => {});
}

// ====================== 6. RATINGS ======================
async function renderRatings(view, demo) {
  const d = await loadData("ratings");
  const sorted = d.entries.slice().sort((a, b) => (b.date || "").localeCompare(a.date || ""));
  const stars = v => { const full = Math.round(n(v)); return "★".repeat(Math.max(0, Math.min(5, full))) + "☆".repeat(5 - Math.max(0, Math.min(5, full))); };
  const platName = p => t(p);

  const cards = PLATFORMS.filter(p => p !== "other" || sorted.some(e => e.platform === "other")).map(p => {
    const es = sorted.filter(e => e.platform === p);
    if (!es.length) return card(platName(p), t("none"), esc(t("no_rating")));
    const [last, prev] = es;
    let delta = "";
    if (prev) {
      const dv = Math.round((n(last.rating) - n(prev.rating)) * 100) / 100;
      if (dv !== 0) delta = ` <span class="delta ${dv > 0 ? "up" : "down"}">${dv > 0 ? "▲" : "▼"} ${Math.abs(dv)}</span>`;
    }
    return card(platName(p), `${n(last.rating).toFixed(1)}${delta}`,
      `<span class="stars">${stars(last.rating)}</span> · ${last.reviews ? esc(last.reviews) + " " + esc(t("reviews").toLowerCase()) + " · " : ""}${esc(last.date)}`);
  }).join("");

  const platSelect = `<select name="platform">${PLATFORMS.map(p => `<option value="${p}">${esc(platName(p))}</option>`).join("")}</select>`;
  view.innerHTML = demo + head(t("tab_ratings"), t("ratings_sub"), `<button class="btn" id="rtExport">${esc(t("export"))}</button>`) +
    `<div class="cards">${cards}</div>
    <div class="panel">
      <div class="panel-head"><h3>${esc(t("history"))}</h3></div>
      <div class="table-wrap"><table>
        <thead><tr><th>${esc(t("date"))}</th><th>${esc(t("platform"))}</th><th class="r">${esc(t("rating"))}</th><th class="r">${esc(t("reviews"))}</th><th>${esc(t("comment"))}</th><th></th></tr></thead>
        <tbody>${sorted.length ? sorted.map(e => `<tr><td>${esc(e.date)}</td><td>${esc(platName(e.platform))}</td>
          <td class="r num"><b>${n(e.rating).toFixed(1)}</b> <span class="stars">${stars(e.rating)}</span></td>
          <td class="r num">${esc(e.reviews || "")}</td><td>${esc(e.comment || "")}</td>
          <td class="r"><button class="icon-btn" data-act="del" data-id="${e.id}" title="${esc(t("delete"))}">✕</button></td></tr>`).join("")
          : `<tr><td colspan="6" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
      </table></div>
      <form class="form-row" id="rtAdd" data-assist="dashboard.ratings.add">
        <label class="w-s">${esc(t("date"))}<input type="date" name="date" value="${todayISO()}" required></label>
        <label class="w-s">${esc(t("platform"))}${platSelect}</label>
        <label class="w-s">${esc(t("rating"))}<input type="number" name="rating" min="0" max="5" step="0.1" required></label>
        <label class="w-s">${esc(t("reviews"))}<input type="number" name="reviews" min="0" step="1"></label>
        <label class="w-l">${esc(t("comment"))}<input type="text" name="comment"></label>
        <button class="btn primary" type="submit">${esc(t("add"))}</button>
      </form>
    </div>`;

  $$("[data-act=del]", view).forEach(b => b.addEventListener("click", () => {
    if (!confirmDel()) return;
    d.entries = d.entries.filter(x => x.id !== b.dataset.id); saveData("ratings"); renderRatings(view, demo);
  }));
  $("#rtAdd", view).addEventListener("submit", ev => {
    ev.preventDefault();
    const f = new FormData(ev.target);
    d.entries.push({ id: uid(), date: f.get("date"), platform: f.get("platform"), rating: n(f.get("rating")),
      reviews: f.get("reviews") ? n(f.get("reviews")) : "", comment: f.get("comment") || "" });
    saveData("ratings"); renderRatings(view, demo);
  });
  $("#rtExport", view).addEventListener("click", () => {
    const out = [[t("date"), t("platform"), t("rating"), t("reviews"), t("comment")]];
    sorted.forEach(e => out.push([e.date, platName(e.platform), n(e.rating), e.reviews || "", e.comment || ""]));
    exportXlsx(`ratings.xlsx`, t("tab_ratings"), out);
  });
}

// ====================== 7. EMPLOYEES ======================
// Everything here is typed in by hand (saved as data "staff"): the employees (role, pay, personal ID / bank
// account for matching salary transfers, the date their salary counts from) and the shifts in the calendar
// (any number per day, from–to, overtime ₾, note). Debts leaves transfers to these employees out.
const PAY_TYPES = ["hour", "shift", "month"];
const empHours = s => { // a shift that ends before it starts goes past midnight
  const mins = x => { const m = String(x || "").match(/^(\d{1,2}):(\d{2})$/); return m ? Number(m[1]) * 60 + Number(m[2]) : NaN; };
  const a = mins(s.from), b = mins(s.to);
  return isNaN(a) || isNaN(b) || a === b ? 0 : (b > a ? b - a : b + 1440 - a) / 60;
};
const fmtHours = h => (Math.round(h * 100) / 100).toLocaleString(S.lang === "ka" ? "ka-GE" : "en-US");

async function renderEmployees(view, demo) {
  if (!S.sal && !S.data.staff) view.innerHTML = demo + `<div class="loading">${esc(t("loading"))}</div>`;
  const [d, fx, sal] = await Promise.all([loadData("staff"), loadData("fixed"), loadSalaries()]);
  if (S.tab !== "employees") return;
  d.employees = d.employees || []; d.shifts = d.shifts || [];
  const links = salLinks(d, sal);
  const ym = S.empMonth;
  const today = todayISO();
  const byId = Object.fromEntries(d.employees.map(e => [e.id, e]));
  const active = d.employees.filter(e => e.active !== false);
  const { html: todayHtml, count: todayCount } = whoWorksToday(d);
  const save = () => { saveData("staff"); renderEmployees(view, demo); };

  // calendar: click a day to edit its shifts
  const [y, m] = ym.split("-").map(Number);
  const lead = (new Date(y, m - 1, 1).getDay() + 6) % 7; // Monday first
  const daysIn = new Date(y, m, 0).getDate();
  const byDay = {};
  d.shifts.forEach(s => { if (byId[s.emp]) (byDay[s.day] = byDay[s.day] || []).push(s); });
  const sortShifts = list => list.sort((a, b) => (a.from || "").localeCompare(b.from || "") || (byId[a.emp]?.name || "").localeCompare(byId[b.emp]?.name || ""));
  let cells = t("days").map(dn => `<div class="cal-head">${esc(dn)}</div>`).join("");
  for (let i = 0; i < lead; i++) cells += `<div class="cal-day out"></div>`;
  for (let dd = 1; dd <= daysIn; dd++) {
    const k = `${ym}-${pad(dd)}`;
    const list = sortShifts(byDay[k] || []);
    const shown = list.slice(0, 5);
    cells += `<div class="cal-day pick ${k === today ? "today" : ""} ${k === S.empDay ? "sel" : ""}" data-day="${k}"><div class="d">${dd}</div>
      ${shown.map(s => `<div class="who" title="${esc(byId[s.emp].name)} ${esc(s.from)}–${esc(s.to)}${n(s.ot) ? " · +" + money(s.ot) : ""}">${esc(s.from)} ${esc(byId[s.emp].name)}${n(s.ot) ? " +" : ""}</div>`).join("")}
      ${list.length > shown.length ? `<div class="more">+${list.length - shown.length}</div>` : ""}</div>`;
  }
  const trail = (7 - ((lead + daysIn) % 7)) % 7;
  for (let i = 0; i < trail; i++) cells += `<div class="cal-day out"></div>`;

  // the chosen day's shifts
  const dayList = S.empDay ? sortShifts(d.shifts.filter(s => s.day === S.empDay && byId[s.emp])) : [];
  const empOptions = sel => d.employees.filter(e => e.active !== false || e.id === sel)
    .map(e => `<option value="${esc(e.id)}" ${e.id === sel ? "selected" : ""}>${esc(e.name || "?")}${e.role ? " · " + esc(e.role) : ""}</option>`).join("");
  const dayHtml = !S.empDay ? "" : `<div class="panel" id="dayPanel"><div class="panel-head"><h3>${esc(t("day_shifts"))} · ${esc(S.empDay)}</h3>
      <div class="actions"><button class="btn small primary" id="shiftAdd" ${active.length ? "" : "disabled"}>${esc(t("add_shift"))}</button><button class="btn small ghost" id="dayClose">✕</button></div></div>
      ${active.length ? "" : `<div class="notice">${esc(t("add_emp_first"))}</div>`}
      <div class="table-wrap"><table class="edit">
        <thead><tr><th>${esc(t("employee"))}</th><th>${esc(t("from_t"))}</th><th>${esc(t("to_t"))}</th><th class="r">${esc(t("hours"))}</th><th class="r">${esc(t("overtime"))} ₾</th><th>${esc(t("note"))}</th><th></th></tr></thead>
        <tbody>${dayList.length ? dayList.map(s => `<tr data-shift="${esc(s.id)}">
          <td><select data-f="emp">${empOptions(s.emp)}</select></td>
          <td><input type="time" data-f="from" value="${esc(s.from)}"></td>
          <td><input type="time" data-f="to" value="${esc(s.to)}"></td>
          <td class="r num">${fmtHours(empHours(s))}</td>
          <td><input type="number" min="0" step="0.01" class="num" data-f="ot" value="${n(s.ot) || ""}" placeholder="0"></td>
          <td><input type="text" data-f="note" value="${esc(s.note || "")}" maxlength="200"></td>
          <td class="r"><button class="icon-btn shift-del" title="${esc(t("delete"))}">✕</button></td></tr>`).join("")
          : `<tr><td colspan="7" class="empty">${esc(t("nobody_today"))}</td></tr>`}</tbody>
      </table></div></div>`;

  // this month per employee
  const monthShifts = d.shifts.filter(s => (s.day || "").slice(0, 7) === ym && byId[s.emp]);
  const sumRows = d.employees.map(e => {
    const mine = monthShifts.filter(s => s.emp === e.id);
    return { e, shifts: mine.length, days: new Set(mine.map(s => s.day)).size, hours: mine.reduce((a, s) => a + empHours(s), 0), ot: mine.reduce((a, s) => a + n(s.ot), 0) };
  }).filter(x => x.shifts);

  // salaries from the bank: the chosen month per employee; a click shows the transfers
  const lineName = c => c.name || (c.key ? t(c.key) : "") || "?";
  const lineOptions = sel => `<option value="">${esc(t("sal_no_line"))}</option>` + fx.categories.map(c => `<option value="${esc(c.id)}" ${c.id === sel ? "selected" : ""}>${esc(lineName(c))}</option>`).join("");
  const salCell = e => {
    const tx = Salaries.inMonth(links.byEmp[e.id], ym), on = S.empSal === e.id;
    if (!links.byEmp[e.id].length) return `<span class="muted">—</span>`;
    return `<button type="button" class="link-btn num emp-sal" aria-expanded="${on}"><b>${money(Salaries.sum(tx))}</b> <span class="muted small">${tx.length ? "× " + tx.length : ""}</span> ${on ? "▴" : "▾"}</button>`;
  };
  const salDetail = e => {
    const all = links.byEmp[e.id], tx = Salaries.inMonth(all, ym), months = [...new Set(all.map(x => x[1].slice(0, 7)))].filter(m => m !== ym);
    return `<tr class="sub"><td colspan="11"><div class="sal-box">
      <div class="sal-title"><b>${esc(e.name || "?")}</b> · ${esc(monthLabel(ym))}: <b class="num">${money(Salaries.sum(tx))}</b></div>
      ${tx.length ? `<table class="sal-tx"><thead><tr><th>${esc(t("date"))}</th><th class="r">${esc(t("amount"))}</th><th>${esc(t("sal_bank"))}</th><th>${esc(t("sal_purpose"))}</th></tr></thead>
        <tbody>${tx.map(x => `<tr><td class="num nowrap">${esc(x[1])}</td><td class="r num"><b>${money(x[2])}</b></td><td>${esc(x[3])}</td><td>${esc(x[4])}</td></tr>`).join("")}</tbody></table>` : `<div class="muted small">${esc(t("sal_none"))}</div>`}
      ${months.length ? `<div class="sal-months"><span class="muted small">${esc(t("sal_other_months"))}:</span> ${months.map(m => `<button type="button" class="btn small" data-sal-month="${m}">${esc(monthLabel(m))} · ${money(Salaries.sum(Salaries.inMonth(all, m)))}</button>`).join("")}</div>` : ""}
    </div></td></tr>`;
  };
  const salTotal = Salaries.sum(d.employees.flatMap(e => Salaries.inMonth(links.byEmp[e.id], ym)));
  const personRow = (p, i, kind) => `<tr><td><b>${esc(p.name || "?")}</b></td><td class="num">${esc(p.pid || "—")}</td><td class="num">${esc(p.ibans.join(", ") || "—")}</td>
      <td class="num nowrap">${esc(p.last)}</td><td class="r num">${p.tx.length}</td><td class="r num">${money(Salaries.sum(p.tx))}</td>
      <td class="r nowrap">${kind === "found" ? `<button type="button" class="btn small primary" data-sal-add="${i}">${esc(t("sal_add"))}</button> <button type="button" class="btn small ghost" data-sal-skip="${i}">${esc(t("sal_ignore"))}</button>`
        : `<button type="button" class="btn small" data-sal-back="${i}">${esc(t("sal_restore"))}</button>`}</td></tr>`;
  const people = (list, kind) => `<div class="table-wrap"><table class="sal-people"><thead><tr><th>${esc(t("employee"))}</th><th>${esc(t("pid"))}</th><th>${esc(t("iban"))}</th><th>${esc(t("sal_last"))}</th><th class="r">${esc(t("sal_count"))}</th><th class="r">${esc(t("sal_sum"))}</th><th></th></tr></thead>
      <tbody>${list.map((p, i) => personRow(p, i, kind)).join("")}</tbody></table></div>`;
  const foundHtml = (sal.error ? `<div class="notice bad">${esc(t("load_failed"))}: ${esc(t("sal_paid"))} · ${esc(sal.error)}</div>` : "") +
    (links.found.length ? `<div class="panel sal-found"><div class="panel-head"><h3>${esc(t("sal_found"))} · ${links.found.length}</h3><span class="muted small">${esc(t("sal_found_sub"))}</span></div>${people(links.found, "found")}</div>` : "");
  const ignoredHtml = links.ignored.length ? `<details class="panel-body" ${S.salIgnored ? "open" : ""} id="salIgnored"><summary class="muted small">${esc(t("sal_ignored"))} · ${links.ignored.length}</summary>${people(links.ignored, "ignored")}</details>` : "";

  // employees list
  const empRows = d.employees.map(e => `<tr data-emp="${esc(e.id)}" class="${e.active === false ? "muted" : ""}">
      <td><input type="text" data-f="name" value="${esc(e.name || "")}" maxlength="80"></td>
      <td><input type="text" data-f="role" value="${esc(e.role || "")}" maxlength="60"></td>
      <td><select data-f="line" class="emp-line">${lineOptions(e.line)}</select></td>
      <td class="r">${salCell(e)}</td>
      <td><select data-f="pay">${PAY_TYPES.map(p => `<option value="${p}" ${p === (e.pay || "month") ? "selected" : ""}>${esc(t("pay_" + p))}</option>`).join("")}</select></td>
      <td><input type="number" min="0" step="0.01" class="num" data-f="rate" value="${n(e.rate) || ""}" placeholder="0"></td>
      <td><input type="text" data-f="pid" value="${esc(e.pid || "")}" maxlength="20"></td>
      <td><input type="text" data-f="iban" value="${esc(e.iban || "")}" maxlength="34" placeholder="GE00…"></td>
      <td><input type="date" data-f="from" value="${esc(e.from || "")}"></td>
      <td><input type="checkbox" data-f="active" ${e.active !== false ? "checked" : ""}></td>
      <td class="r"><button class="icon-btn emp-del" title="${esc(t("delete"))}">✕</button></td></tr>${S.empSal === e.id ? salDetail(e) : ""}`).join("");

  view.innerHTML = demo + head(t("tab_employees"), t("employees_sub"), "") + foundHtml +
    `<div class="panel"><div class="panel-head"><h3>${esc(t("working_today"))} · ${esc(today)}</h3><span class="muted small">${todayCount}</span></div>
      <div class="panel-body">${todayHtml}</div></div>
    <div class="panel"><div class="panel-head" data-assist="dashboard.employees.shifts"><h3>${esc(t("calendar"))}</h3>
      <div class="actions"><span class="muted small">${esc(t("click_day"))}</span><button class="btn small" id="empPrev">${t("prev")}</button><b>${esc(monthLabel(ym))}</b><button class="btn small" id="empNext">${t("next")}</button></div></div>
      <div class="calendar">${cells}</div></div>
    ${dayHtml}
    <div class="panel"><div class="panel-head"><h3>${esc(t("month_summary"))} · ${esc(monthLabel(ym))}</h3></div>
      <div class="table-wrap"><table>
        <thead><tr><th>${esc(t("employee"))}</th><th>${esc(t("role"))}</th><th class="r">${esc(t("shifts_n"))}</th><th class="r">${esc(t("hours"))}</th><th class="r">${esc(t("overtime"))}</th></tr></thead>
        <tbody>${sumRows.length ? sumRows.map(x => `<tr><td>${esc(x.e.name || "?")}</td><td class="muted">${esc(x.e.role || "")}</td>
          <td class="r num">${x.shifts}${x.days !== x.shifts ? ` <span class="muted small">(${x.days} ${esc(t("days_n"))})</span>` : ""}</td>
          <td class="r num">${fmtHours(x.hours)}</td><td class="r num">${x.ot ? money(x.ot) : "—"}</td></tr>`).join("")
          : `<tr><td colspan="5" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
      </table></div></div>
    <div class="panel"><div class="panel-head"><h3>${esc(t("emp_list"))} · ${d.employees.length}</h3>
      <div class="actions"><button class="btn small emp-nav" data-d="-1">${t("prev")}</button><b>${esc(monthLabel(ym))}</b><button class="btn small emp-nav" data-d="1">${t("next")}</button>
        <span class="muted small">${esc(t("sal_paid"))}: <b class="num">${money(salTotal)}</b></span><button class="btn small primary" id="empAdd" data-assist="dashboard.employees.add">${esc(t("add_emp"))}</button></div></div>
      <div class="table-wrap"><table class="edit emp-table">
        <thead><tr><th>${esc(t("name"))}</th><th>${esc(t("role"))}</th><th>${esc(t("sal_line"))}</th><th class="r">${esc(t("sal_paid"))} · ${esc(monthLabel(ym))}</th><th>${esc(t("pay_type"))}</th><th>${esc(t("rate"))} ₾</th><th>${esc(t("pid"))}</th><th>${esc(t("iban"))}</th><th>${esc(t("count_from"))}</th><th>${esc(t("active"))}</th><th></th></tr></thead>
        <tbody>${empRows || `<tr><td colspan="11" class="empty">${esc(t("no_entries"))}</td></tr>`}</tbody>
      </table></div>${ignoredHtml}
      <div class="panel-body muted small">${esc(t("emp_hint"))}</div></div>`;

  $$(".emp-nav", view).forEach(b => b.addEventListener("click", () => { S.empMonth = ymShift(ym, Number(b.dataset.d)); S.empDay = ""; renderEmployees(view, demo); }));
  $$("[data-sal-month]", view).forEach(b => b.addEventListener("click", () => { S.empMonth = b.dataset.salMonth; S.empDay = ""; renderEmployees(view, demo); }));
  $$("[data-sal-add]", view).forEach(b => b.addEventListener("click", () => {
    const e = Salaries.employee(links.found[b.dataset.salAdd], uid(), today);
    d.employees.push(e);
    toast(t(e.active ? "sal_added" : "sal_added_off"));
    save();
  }));
  $$("[data-sal-skip]", view).forEach(b => b.addEventListener("click", () => { d.ignored = [...new Set([...(d.ignored || []), ...Salaries.ids(links.found[b.dataset.salSkip])])]; save(); }));
  $$("[data-sal-back]", view).forEach(b => b.addEventListener("click", () => { const k = new Set(Salaries.ids(links.ignored[b.dataset.salBack])); d.ignored = (d.ignored || []).filter(x => !k.has(x)); save(); }));
  $("#salIgnored", view)?.addEventListener("toggle", e => { S.salIgnored = e.target.open; });
  $("#empPrev", view).addEventListener("click", () => { S.empMonth = ymShift(ym, -1); S.empDay = ""; renderEmployees(view, demo); });
  $("#empNext", view).addEventListener("click", () => { S.empMonth = ymShift(ym, 1); S.empDay = ""; renderEmployees(view, demo); });
  $$("[data-day]", view).forEach(c => c.addEventListener("click", () => {
    S.empDay = c.dataset.day; renderEmployees(view, demo).then(() => $("#dayPanel")?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  }));
  if (S.empDay) {
    $("#dayClose", view).addEventListener("click", () => { S.empDay = ""; renderEmployees(view, demo); });
    $("#shiftAdd", view).addEventListener("click", () => {
      const last = dayList[dayList.length - 1];
      const busy = new Set(dayList.map(s => s.emp));
      const emp = (active.find(e => !busy.has(e.id)) || active[0]).id;
      d.shifts.push({ id: uid(), emp, day: S.empDay, from: last?.from || "10:00", to: last?.to || "18:00", ot: 0, note: "" });
      save();
    });
    $$("tr[data-shift]", view).forEach(tr => {
      const s = d.shifts.find(x => x.id === tr.dataset.shift);
      $$("[data-f]", tr).forEach(inp => inp.addEventListener("change", () => {
        const f = inp.dataset.f;
        if ((f === "from" || f === "to") && !/^\d{2}:\d{2}$/.test(inp.value)) { toast(t("bad_time")); inp.value = s[f]; return; }
        s[f] = f === "ot" ? Math.max(0, n(inp.value)) : inp.value.trim();
        save();
      }));
      $(".shift-del", tr).addEventListener("click", () => { d.shifts = d.shifts.filter(x => x !== s); save(); });
    });
  }
  $("#empAdd", view).addEventListener("click", () => {
    d.employees.push({ id: uid(), name: "", role: "", pay: "month", rate: 0, pid: "", iban: "", from: "", active: true, line: "" });
    saveData("staff");
    renderEmployees(view, demo).then(() => { const rows = $$("tr[data-emp]", view); $("[data-f=name]", rows[rows.length - 1])?.focus(); });
  });
  $$("tr[data-emp]", view).forEach(tr => {
    const e = byId[tr.dataset.emp];
    $(".emp-sal", tr)?.addEventListener("click", () => { S.empSal = S.empSal === e.id ? "" : e.id; renderEmployees(view, demo); });
    $$("[data-f]", tr).forEach(inp => inp.addEventListener("change", () => {
      const f = inp.dataset.f;
      if (f === "active") e.active = inp.checked;
      else if (f === "rate") e.rate = Math.max(0, n(inp.value));
      else if (f === "iban") e.iban = inp.value.replace(/\s+/g, "").toUpperCase();
      else e[f] = inp.value.trim();
      save();
    }));
    $(".emp-del", tr).addEventListener("click", () => {
      // someone with shifts is switched off instead: their shifts and salary history stay
      if (d.shifts.some(s => s.emp === e.id)) { e.active = false; toast(t("emp_deactivated")); }
      else d.employees = d.employees.filter(x => x !== e);
      save();
    });
  });
}

// ====================== 8. TASKS ======================
async function renderTasks(view, demo) {
  const d = await loadData("tasks");
  const today = todayISO();
  // keep daily history small: drop done-marks older than 60 days
  const cutoff = new Date(Date.now() - 60 * 86400000).toISOString().slice(0, 10);
  d.daily.forEach(x => { x.done = Object.fromEntries(Object.entries(x.done || {}).filter(([k]) => k >= cutoff)); });

  const doneToday = d.daily.filter(x => x.done && x.done[today]).length;
  const pct = d.daily.length ? Math.round(doneToday / d.daily.length * 100) : 0;
  const overall = d.overall.slice().sort((a, b) => (a.done - b.done) || (a.due || "9999").localeCompare(b.due || "9999"));
  const openCount = d.overall.filter(x => !x.done).length;

  const dailyHtml = d.daily.length ? `<ul class="task-list">${d.daily.map(x => {
    const done = !!(x.done && x.done[today]);
    return `<li class="task ${done ? "done" : ""}"><input type="checkbox" data-kind="daily" data-id="${x.id}" ${done ? "checked" : ""}>
      <span class="title">${esc(x.title)}</span><span class="meta">${esc(x.assignee || "")}</span>
      <button class="icon-btn" data-del="daily" data-id="${x.id}" title="${esc(t("delete"))}">✕</button></li>`;
  }).join("")}</ul>` : `<div class="empty">${esc(t("no_tasks"))}</div>`;

  const overallHtml = overall.length ? `<ul class="task-list">${overall.map(x => {
    const late = !x.done && x.due && x.due < today;
    return `<li class="task ${x.done ? "done" : ""}"><input type="checkbox" data-kind="overall" data-id="${x.id}" ${x.done ? "checked" : ""}>
      <span class="title">${x.label === "check" ? `<span class="pill warn">${esc(t("needs_check"))}</span> ` : ""}${esc(x.title)}${x.assignee ? ` <span class="muted small">· ${esc(x.assignee)}</span>` : ""}${x.note ? `<div class="muted small">${esc(x.note)}</div>` : ""}</span>
      <span class="meta ${late ? "late" : ""}">${x.due ? (late ? "! " : "") + esc(x.due) : ""}</span>
      <button class="icon-btn" data-del="overall" data-id="${x.id}" title="${esc(t("delete"))}">✕</button></li>`;
  }).join("")}</ul>` : `<div class="empty">${esc(t("no_tasks"))}</div>`;

  view.innerHTML = demo + head(t("tab_tasks"), t("tasks_sub")) +
    `<div class="cards">
      ${card(t("done_today"), `${doneToday} / ${d.daily.length}`, `<div class="progress"><div style="width:${pct}%"></div></div>`, "hero")}
      ${card(t("open_tasks"), String(openCount))}
    </div>
    <div class="grid-2">
      <div class="panel"><div class="panel-head"><h3>${esc(t("daily_tasks"))}</h3><span class="muted small">${esc(today)}</span></div>
        ${dailyHtml}
        <form class="form-row" id="addDaily" data-assist="dashboard.tasks.add_daily">
          <label class="w-l">${esc(t("task"))}<input type="text" name="title" required></label>
          <label>${esc(t("assignee"))}<input type="text" name="assignee"></label>
          <button class="btn primary" type="submit">${esc(t("add"))}</button>
        </form></div>
      <div class="panel"><div class="panel-head"><h3>${esc(t("overall_tasks"))}</h3></div>
        ${overallHtml}
        <form class="form-row" id="addOverall" data-assist="dashboard.tasks.add_overall">
          <label class="w-l">${esc(t("task"))}<input type="text" name="title" required></label>
          <label>${esc(t("assignee"))}<input type="text" name="assignee"></label>
          <label class="w-s">${esc(t("due"))}<input type="date" name="due"></label>
          <button class="btn primary" type="submit">${esc(t("add"))}</button>
        </form></div>
    </div>`;

  $$("input[type=checkbox]", view).forEach(cb => cb.addEventListener("change", () => {
    if (cb.dataset.kind === "daily") {
      const x = d.daily.find(v => v.id === cb.dataset.id); if (!x) return;
      x.done = x.done || {}; if (cb.checked) x.done[today] = true; else delete x.done[today];
    } else {
      const x = d.overall.find(v => v.id === cb.dataset.id); if (!x) return;
      x.done = cb.checked; x.doneAt = cb.checked ? today : null;
    }
    saveData("tasks"); renderTasks(view, demo);
  }));
  $$("[data-del]", view).forEach(b => b.addEventListener("click", () => {
    if (!confirmDel()) return;
    const k = b.dataset.del; d[k] = d[k].filter(v => v.id !== b.dataset.id); saveData("tasks"); renderTasks(view, demo);
  }));
  $("#addDaily", view).addEventListener("submit", ev => {
    ev.preventDefault(); const f = new FormData(ev.target);
    d.daily.push({ id: uid(), title: f.get("title").trim(), assignee: (f.get("assignee") || "").trim(), done: {} });
    saveData("tasks"); renderTasks(view, demo);
  });
  $("#addOverall", view).addEventListener("submit", ev => {
    ev.preventDefault(); const f = new FormData(ev.target);
    d.overall.push({ id: uid(), title: f.get("title").trim(), assignee: (f.get("assignee") || "").trim(), due: f.get("due") || "", done: false, createdAt: today });
    saveData("tasks"); renderTasks(view, demo);
  });
}

// ====================== demo data ======================
// ====================== 10. DOCUMENTS ======================
// Wolt / Glovo / Bolt reports read from Gmail (server: docs.js). Filters: app, search, dates (all by default).
// A row opens the email (read from Gmail when opened, in a sandbox without scripts) and its files:
// PDF opens in a new tab, Excel / CSV are shown right here, everything can be downloaded.
// Two sub-tabs: „ყველა დოკუმენტი“ and „გასაგზავნი“ (reports waiting for approval; approved ones are sent from the
// connected Gmail to the recipients). Rows can be ticked: ticked ones (or all shown) download as one ZIP with a
// folder per app, are added to „გასაგზავნი“, or are approved there.
const DOC_SRCS = ["wolt", "glovo", "bolt"];
const docQuery = () => {
  const D = S.docs, r = (S.ranges || {}).docs;
  const p = new URLSearchParams();
  if (D.box === "out") p.set("box", "out");
  if (D.src) p.set("src", D.src);
  if (D.q.trim()) p.set("q", D.q.trim());
  if (r) { p.set("from", r.from); p.set("to", r.to); }
  const s = p.toString();
  return s ? "?" + s : "";
};
const fmtSize = b => (b >= 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB");
const fmtWhen = iso => { const d = new Date(iso); return isNaN(d) ? "" : `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const isSheet = f => /spreadsheet|excel|text\/csv/.test(f.type) || /\.(xlsx|xls|csv)$/i.test(f.name);
const docFileUrl = (f, dl) => `${API}/docs/file?fid=${f.fid}${dl ? "&dl=1" : ""}`;
const docErr = code => (code === "reconnect" ? t("docs_reconnect") : code === "not_configured" ? t("docs_not_configured") : `${t("docs_err")}: ${code}`);

const newDocs = () => ({ src: "", q: "", open: "", data: null, box: "all", sel: new Set() });
async function renderDocuments(view, demo, message = "") {
  const D = S.docs || (S.docs = newDocs());
  // back from Google's sign-in: /dashboard/?gmail=<result>#documents
  const g = new URLSearchParams(location.search).get("gmail");
  let startSync = false;
  if (g) {
    history.replaceState(null, "", location.pathname + location.hash);
    if (g === "ok") { toast(t("gm_ok")); startSync = true; }
    else if (g === "ok_nosend") { toast(t("gm_ok_nosend")); startSync = true; message = t("gm_ok_nosend"); }
    else return renderDocuments(view, demo, t("gm_" + g) !== "gm_" + g ? t("gm_" + g) : g);
  }
  if (!D.data) view.innerHTML = demo + `<div class="loading">${esc(t("loading"))}</div>`;
  D.data = await api("/docs" + docQuery());
  docPruneSel();
  const r = D.data, range = (S.ranges || {}).docs;

  if (!r.connected || r.broken) {
    view.innerHTML = demo + head(t("tab_documents"), t("docs_sub")) +
      (message ? `<div class="notice bad">${esc(message)}</div>` : "") +
      (r.broken ? `<div class="notice bad">${esc(t("docs_reconnect"))}</div>` : "") +
      `<div class="panel"><div class="panel-body doc-connect">
        <h3>${esc(t("docs_connect_title"))}</h3>
        ${r.configured ? `<p>${esc(t("docs_connect_steps"))}</p><p class="muted small">${esc(t("docs_readonly"))}</p>
          <a class="btn primary" href="${API}/gmail/connect">${esc(t("docs_connect"))}</a>`
        : `<p class="notice bad">${esc(t("docs_not_configured"))}</p>`}
      </div></div>` + (r.sync.total ? `<div id="docList"></div>` : "");
    if (r.sync.total) { $("#docList", view).innerHTML = docListHtml(r); wireDocList(view); }
    return;
  }

  view.innerHTML = demo + head(t("tab_documents"), t("docs_sub"),
    `<div class="range-pick"><button class="btn range-btn" id="rangeBtn" type="button"> ${esc(range ? rangeLabel(range) : t("docs_all_dates"))}</button><div class="rc-pop panel" id="calPop" hidden></div></div>
     ${range ? `<button class="btn small" id="docClearDates" title="${esc(t("docs_clear_dates"))}">✕</button>` : ""}
     <button class="btn" id="docRefresh" data-assist="dashboard.documents.refresh">${esc(t("docs_refresh"))}</button>`) +
    (message ? `<div class="notice bad">${esc(message)}</div>` : "") +
    `<div class="seg doc-box" id="docBox"></div>
    <div id="docSendPanel"></div>
    <div class="doc-bar">
      <div class="seg doc-src" id="docSrc"></div>
      <input type="search" class="doc-search" id="docSearch" placeholder="${esc(t("docs_search"))}" value="${esc(D.q)}">
    </div>
    <div class="doc-status muted small" id="docStatus"></div>
    <div class="doc-tools" id="docTools" data-assist="dashboard.documents.download"></div>
    <div id="docList"></div>
    <div class="doc-foot muted small">${esc(t("docs_connected_as").replace("{email}", r.email || "—"))} ·
      <button class="linkish" id="docDisconnect" data-assist="dashboard.documents.gmail">${esc(t("docs_disconnect"))}</button> · ${esc(t("docs_readonly"))}</div>`;

  docsPaint(view);
  docSendPanel(view);
  wireCalendar(view, "docs", () => renderDocuments(view, demo));
  $("#docClearDates", view)?.addEventListener("click", () => { const x = { ...(S.ranges || {}) }; delete x.docs; S.ranges = x; renderDocuments(view, demo); });
  $("#docRefresh", view).addEventListener("click", () => docsSync(view, true));
  $("#docSearch", view).addEventListener("input", e => {
    D.q = e.target.value;
    clearTimeout(S.docTimer);
    S.docTimer = setTimeout(() => docsReload(view).catch(err => toast(err.message)), 300);
  });
  $("#docDisconnect", view).addEventListener("click", async () => {
    if (!confirm(t("docs_disconnect_q"))) return;
    await api("/gmail/disconnect", { method: "POST", body: {} });
    renderDocuments(view, demo);
  });
  // first fill, a step left over, or nothing checked for an hour: carry on by itself
  const stale = !r.sync.runAt || Date.now() - Date.parse(r.sync.runAt) > 60 * 60e3;
  if (startSync || (r.sync.pending && !r.sync.capped && !r.sync.error) || stale) docsSync(view, startSync);
}

// the parts that change while searching / syncing (the search box keeps its focus)
function docsPaint(view) {
  const D = S.docs, r = D.data;
  const src = $("#docSrc", view);
  if (src) {
    src.innerHTML = [["", t("docs_all"), r.counts.all], ...DOC_SRCS.map(k => [k, t(k), r.counts[k]])]
      .map(([k, label, c]) => `<button type="button" data-src="${k}" class="${D.src === k ? "on" : ""}">${esc(label)} <span class="doc-count">${c}</span></button>`).join("");
    $$("button", src).forEach(b => b.addEventListener("click", () => { D.src = b.dataset.src; docsReload(view).catch(err => toast(err.message)); }));
  }
  const box = $("#docBox", view);
  if (box && r.boxes) {
    box.innerHTML = [["all", t("docs_box_all"), r.boxes.all], ["out", t("docs_box_out"), r.boxes.out]]
      .map(([k, label, c]) => `<button type="button" data-box="${k}" class="${(D.box || "all") === k ? "on" : ""}">${k === "out" ? "✉ " : ""}${esc(label)} <span class="doc-count">${c}</span></button>`).join("");
    $$("button", box).forEach(b => b.addEventListener("click", async () => {
      if (D.box === b.dataset.box) return;
      D.box = b.dataset.box; D.open = ""; D.sel = new Set();
      await docsReload(view).catch(err => toast(err.message));
      docSendPanel(view);
    }));
  }
  const st = $("#docStatus", view);
  if (st) {
    const s = r.sync;
    st.innerHTML = [
      S.docsSending ? `✉ ${esc(t("docs_sending").replace("{d}", S.docsSending.d).replace("{n}", S.docsSending.n))}` : "",
      S.docsZip ? `⬇ ${esc(t("docs_zip_making").replace("{d}", S.docsZip.d).replace("{n}", S.docsZip.n))}` : "",
      S.docsSyncing ? ` ${esc(t("docs_checking"))}` : s.runAt ? esc(t("docs_last").replace("{t}", fmtWhen(s.runAt))) : "",
      s.pending && !s.capped ? esc(t("docs_pending").replace("{n}", s.pending)) : "",
      s.capped ? esc(t("docs_capped")) : "",
      s.error ? `<span class="bad-text">${esc(docErr(s.error))}</span>` : "",
    ].filter(Boolean).join(" · ");
  }
  docToolsPaint(view);
  $("#docList", view).innerHTML = docListHtml(r);
  wireDocList(view);
}

async function docsReload(view) {
  S.docs.data = await api("/docs" + docQuery());
  docPruneSel();
  if (S.tab === "documents") docsPaint(view);
}

// ticks only ever cover rows that are shown
function docPruneSel() {
  const D = S.docs;
  if (!D.sel) D.sel = new Set();
  const shown = new Set((D.data?.items || []).map(d => d.id));
  for (const id of [...D.sel]) if (!shown.has(id)) D.sel.delete(id);
}

// the buttons above the list: download (ticked / all shown), add to „გასაგზავნი“, approve
function docToolsPaint(view) {
  const D = S.docs, r = D.data, el = $("#docTools", view);
  if (!el || !r) return;
  const items = r.items, sel = items.filter(d => D.sel.has(d.id)), busy = !!(S.docsSending || S.docsZip);
  const out = D.box === "out";
  const dis = c => (c && !busy ? "" : "disabled");
  el.innerHTML = !items.length ? "" : `<span class="muted small">${esc(t("docs_sel").replace("{n}", sel.length))}</span>
    <button class="btn small" id="docDlSel" ${dis(sel.length)}>⬇ ${esc(t("docs_dl_sel"))}</button>
    <button class="btn small" id="docDlAll" ${dis(items.length)}>⬇ ${esc(t("docs_dl_all").replace("{n}", items.length))}</button>
    ${out ? `<span class="doc-tools-gap"></span>
      <button class="btn small primary" id="docApproveSel" ${dis(sel.length)}>✓ ${esc(t("docs_approve_sel").replace("{n}", sel.length))}</button>
      <button class="btn small primary" id="docApproveAll" ${dis(items.length)}>✓ ${esc(t("docs_approve_all").replace("{n}", items.length))}</button>`
    : `<button class="btn small" id="docToOut" ${dis(sel.some(d => !d.out))}>✉ ${esc(t("docs_to_out"))}</button>`}`;
  $("#docDlSel", el)?.addEventListener("click", () => docsZip(view, sel));
  $("#docDlAll", el)?.addEventListener("click", () => docsZip(view, items));
  $("#docApproveSel", el)?.addEventListener("click", () => docsApprove(view, sel.map(d => d.id)));
  $("#docApproveAll", el)?.addEventListener("click", () => docsApprove(view, items.map(d => d.id)));
  $("#docToOut", el)?.addEventListener("click", async () => {
    const ids = sel.filter(d => !d.out).map(d => d.id);
    if (!ids.length) return toast(t("docs_out_none_new"));
    try {
      const x = await api("/docs/queue", { method: "POST", body: { ids } });
      toast(t("docs_out_added").replace("{n}", x.added || 0));
      D.sel = new Set();
      await docsReload(view);
    } catch (e) { toast(e.message); }
  });
}

// recipients + automatic sending (only in „გასაგზავნი“)
function docSendPanel(view) {
  const D = S.docs, r = D.data, el = $("#docSendPanel", view);
  if (!el) return;
  if (D.box !== "out" || !r?.send) { el.innerHTML = ""; return; }
  const s = r.send;
  el.innerHTML = `<div class="panel doc-send"><div class="panel-body">
    ${s.canSend ? "" : `<div class="notice bad">${esc(t("docs_need_send"))} <a class="btn small" href="${API}/gmail/connect">${esc(t("docs_reconnect_btn"))}</a></div>`}
    <div class="doc-to" data-assist="dashboard.documents.recipients"><b>${esc(t("docs_to"))}:</b>
      ${s.to.map(a => `<span class="doc-chip">${esc(a)}<button type="button" data-rm="${esc(a)}" title="${esc(t("docs_to_remove"))}" ${s.to.length < 2 ? "disabled" : ""}>✕</button></span>`).join("")}
      <span class="doc-to-add"><input type="email" id="docToNew" placeholder="${esc(t("docs_to_new"))}" maxlength="120">
      <button class="btn small" id="docToAdd" type="button">+ ${esc(t("docs_to_add"))}</button></span></div>
    <label class="doc-auto"><input type="checkbox" id="docAuto" ${s.auto ? "checked" : ""}> <b>${esc(t("docs_auto"))}</b>
      <span class="muted small">${esc(t("docs_auto_hint"))}</span></label>
    <div class="muted small">${esc(t("docs_out_since").replace("{d}", dmy(s.since)))}</div>
  </div></div>`;
  const save = async body => {
    try {
      const x = await api("/docs/settings", { method: "POST", body });
      if (x.error) { toast(x.error === "bad_email" ? `${t("docs_to_bad")}: ${x.email}` : x.error === "too_many_recipients" ? t("docs_to_many") : x.error === "no_recipients" ? t("docs_to_last") : x.error); return false; }
      Object.assign(r.send, { to: x.to, auto: x.auto });
      docSendPanel(view);
      return true;
    } catch (e) { toast(e.message); return false; }
  };
  const add = () => {
    const v = $("#docToNew", el).value.trim().toLowerCase();
    if (!v) return;
    if (!/^[^\s@<>(),;:"]+@[a-z0-9-]+(\.[a-z0-9-]+)+$/i.test(v)) return toast(t("docs_to_bad"));
    if (s.to.length >= 10) return toast(t("docs_to_many"));
    save({ to: [...s.to, v] });
  };
  $("#docToAdd", el).addEventListener("click", add);
  $("#docToNew", el).addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); add(); } });
  $$("[data-rm]", el).forEach(b => b.addEventListener("click", () => save({ to: s.to.filter(a => a !== b.dataset.rm) })));
  $("#docAuto", el).addEventListener("change", async e => {
    const on = e.target.checked;
    if (on && !confirm(t("docs_auto_on_q").replace("{to}", s.to.join(", ")))) { e.target.checked = false; return; }
    if (await save({ auto: on })) toast(t(on ? "docs_auto_on" : "docs_auto_off")); else e.target.checked = !on;
  });
}

// approve = send, one document per request (each one is a separate email)
async function docsApprove(view, ids) {
  const D = S.docs, s = D.data?.send;
  if (!ids.length || S.docsSending) return;
  if (!s?.canSend) return toast(t("docs_need_send"));
  if (!confirm(t("docs_send_q").replace("{n}", ids.length).replace("{to}", s.to.join(", ")))) return;
  S.docsSending = { d: 0, n: ids.length };
  docsPaint(view);
  let okN = 0, bad = 0, lastErr = "";
  try {
    for (const id of ids) {
      if (DEMO) { okN++; S.docsSending.d++; continue; }
      const x = await api("/docs/send", { method: "POST", body: { id } }).catch(e => ({ error: e.message }));
      S.docsSending.d++;
      if (x.ok) okN++; else if (x.error !== "already_sent") { bad++; lastErr = x.error; }
      if (S.tab === "documents") docsPaint(view);
      if (["no_send", "reconnect", "not_connected"].includes(x.error)) break;
    }
  } finally {
    S.docsSending = null;
    D.sel = new Set();
    toast([okN ? t("docs_sent_ok").replace("{n}", okN) : "", bad ? `${t("docs_sent_fail").replace("{n}", bad)} — ${docSendErr(lastErr)}` : ""].filter(Boolean).join(" · ") || t("docs_out_empty"));
    if (S.tab === "documents") await docsReload(view).catch(e => toast(e.message));
  }
}
const docSendErr = code => (code === "too_big" ? t("docs_err_too_big") : code === "no_send" ? t("docs_err_no_send") : code === "reconnect" ? t("docs_reconnect") : code);

// ── ZIP: one file, a folder per app, files named "<day> <name>" ──
const ZIP_DIR = { wolt: "Wolt", glovo: "Glovo", bolt: "Bolt Food" };
const CRC_TABLE = (() => { const tb = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; tb[n] = c >>> 0; } return tb; })();
function crc32(b) { let c = 0xffffffff; for (let i = 0; i < b.length; i++) c = CRC_TABLE[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }
// entries: [{ name, bytes: Uint8Array }] → a ZIP Blob (stored, not compressed: PDF / XLSX are compressed already)
function makeZip(entries, now = new Date()) {
  const te = new TextEncoder(), parts = [], central = [];
  const time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const date = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  let off = 0;
  for (const e of entries) {
    const nm = te.encode(e.name), crc = crc32(e.bytes), n = e.bytes.length;
    const h = new DataView(new ArrayBuffer(30));
    h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, 0, true);
    h.setUint16(10, time, true); h.setUint16(12, date, true); h.setUint32(14, crc, true); h.setUint32(18, n, true); h.setUint32(22, n, true);
    h.setUint16(26, nm.length, true); h.setUint16(28, 0, true);
    parts.push(new Uint8Array(h.buffer), nm, e.bytes);
    const c = new DataView(new ArrayBuffer(46));
    c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true); c.setUint16(10, 0, true);
    c.setUint16(12, time, true); c.setUint16(14, date, true); c.setUint32(16, crc, true); c.setUint32(20, n, true); c.setUint32(24, n, true);
    c.setUint16(28, nm.length, true); c.setUint32(42, off, true);
    central.push(new Uint8Array(c.buffer), nm);
    off += 30 + nm.length + n;
  }
  const size = central.reduce((a, x) => a + x.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, entries.length, true); end.setUint16(10, entries.length, true);
  end.setUint32(12, size, true); end.setUint32(16, off, true);
  return new Blob([...parts, ...central, new Uint8Array(end.buffer)], { type: "application/zip" });
}

async function docsZip(view, docs) {
  if (S.docsZip) return;
  if (DEMO) return toast(t("docs_zip_demo"));
  const jobs = [], used = new Set(), links = [];
  const unique = path => { let p = path, i = 2; const dot = path.lastIndexOf("."); while (used.has(p.toLowerCase())) p = dot > path.lastIndexOf("/") ? `${path.slice(0, dot)} (${i++})${path.slice(dot)}` : `${path} (${i++})`; used.add(p.toLowerCase()); return p; };
  for (const d of docs) {
    for (const f of d.files) jobs.push({ f, path: unique(`${ZIP_DIR[d.src] || d.src}/${d.day} ${f.name}`.replace(/[\\:*?"<>|]+/g, " ")) });
    for (const l of d.links) if (l.url) links.push(`${d.day}  ${t(d.src)}  ${l.label}\n${l.url}\n`);
  }
  if (!jobs.length && !links.length) return toast(t("docs_zip_none"));
  S.docsZip = { d: 0, n: jobs.length };
  docsPaint(view);
  const entries = [];
  let missing = 0;
  try {
    for (const j of jobs) {
      try {
        const res = await fetch(docFileUrl(j.f, true), { credentials: "same-origin" });
        if (!res.ok) throw new Error();
        entries.push({ name: j.path, bytes: new Uint8Array(await res.arrayBuffer()) });
      } catch { missing++; }
      S.docsZip.d++;
      if (S.tab === "documents") docsPaint(view);
    }
    if (links.length) entries.push({ name: `${t("docs_links_file")}.txt`, bytes: new TextEncoder().encode("\ufeff" + links.join("\n").replace(/\n/g, "\r\n")) });
    const r = (S.ranges || {}).docs;
    const name = r ? `documents_${r.from}_${r.to}.zip` : `documents_${todayISO()}.zip`;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(makeZip(entries));
    a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60e3);
    toast(t("docs_zip_done").replace("{n}", entries.length) + (missing ? " · " + t("docs_zip_missing").replace("{n}", missing) : ""));
  } finally {
    S.docsZip = null;
    if (S.tab === "documents" && S.docs.data) docsPaint(view);
  }
}

async function docsSync(view, force) {
  if (S.docsSyncing || DEMO) return;
  S.docsSyncing = true;
  docsPaint(view);
  try {
    for (let i = 0; i < 40; i++) {
      const r = await api("/docs/sync" + (force && i === 0 ? "?force=1" : ""), { method: "POST", body: {} });
      if (S.tab !== "documents") return;
      await docsReload(view);
      if (r.error || !r.pending || r.capped) break;
    }
  } catch (e) { toast(e.message); }
  finally { S.docsSyncing = false; if (S.tab === "documents" && S.docs.data) docsPaint(view); }
}

function docListHtml(r) {
  const D = S.docs;
  if (!r.items.length) return `<div class="panel"><div class="empty">${esc(D.box === "out" ? t("docs_out_empty") : r.sync.total ? t("docs_none") : t("docs_empty_first"))}</div></div>`;
  const allOn = r.items.every(d => D.sel.has(d.id));
  const rows = r.items.map(d => {
    const open = D.open === d.id;
    const nFiles = d.files.length + d.links.length;
    const st = d.out === "sent" ? `<span class="doc-st ok">✉ ${esc(t("docs_st_sent").replace("{t}", fmtWhen(d.sentAt)))}</span>`
      : d.sendErr ? `<span class="doc-st bad">⚠ ${esc(t("docs_st_err").replace("{e}", docSendErr(d.sendErr)))}</span>`
      : d.out === "wait" ? `<span class="doc-st wait"> ${esc(t("docs_st_wait"))}</span>` : "";
    return `<tr class="doc-row ${open ? "open" : ""} ${D.sel.has(d.id) ? "sel" : ""}" data-id="${esc(d.id)}">
        <td class="doc-tick"><input type="checkbox" data-tick="${esc(d.id)}" ${D.sel.has(d.id) ? "checked" : ""} aria-label="✓"></td>
        <td class="num nowrap">${esc(fmtWhen(d.date))}</td>
        <td><span class="pill doc-app ${esc(d.src)}">${esc(t(d.src))}</span></td>
        <td><div class="doc-subj">${esc(d.subject)}</div><div class="muted small doc-snip">${esc(d.snippet)}</div>${st}</td>
        <td class="num nowrap">${d.period ? esc(`${dm(d.period.from)}–${dmy(d.period.to)}`) : ""}</td>
        <td class="r nowrap">${nFiles ? ` ${nFiles}` : ""}</td></tr>` +
      (open ? `<tr class="doc-detail"><td colspan="6">${docDetailHtml(d, r.email)}</td></tr>` : "");
  }).join("");
  return `<div class="panel"><div class="table-wrap"><table class="doc-table">
    <thead><tr><th class="doc-tick"><input type="checkbox" id="docTickAll" ${allOn ? "checked" : ""} title="${esc(t("docs_sel_all"))}" aria-label="${esc(t("docs_sel_all"))}"></th><th>${esc(t("docs_date"))}</th><th>${esc(t("docs_app"))}</th><th>${esc(t("docs_title"))}</th><th>${esc(t("docs_period"))}</th><th class="r">${esc(t("docs_files"))}</th></tr></thead>
    <tbody>${rows}</tbody></table></div></div>`;
}

function docDetailHtml(d, email) {
  const files = d.files.map(f => `<div class="doc-file">
      <span class="doc-fname">${/pdf/.test(f.type) ? "" : isSheet(f) ? "" : ""} ${esc(f.label ? `${f.label} — ${f.name}` : f.name)} <span class="muted small">${esc(fmtSize(f.size))}</span></span>
      <span class="actions">
        ${/pdf/.test(f.type) ? `<a class="btn small" href="${docFileUrl(f)}" target="_blank" rel="noopener">${esc(t("docs_view"))}</a>`
          : isSheet(f) ? `<button class="btn small" data-sheet="${esc(f.fid)}" data-name="${esc(f.name)}">${esc(t("docs_view"))}</button>` : ""}
        <a class="btn small" href="${docFileUrl(f, true)}" download>⬇ ${esc(t("docs_download"))}</a>
      </span></div><div class="doc-sheet" id="sheet-${esc(f.fid)}" hidden></div>`).join("");
  const links = d.links.map(l => `<div class="doc-file">
      <span class="doc-fname"> ${l.url ? `<a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.label)}</a>` : esc(l.label)}</span>
      ${l.note ? `<span class="muted small">${esc(t("docs_link_" + l.note))}</span>` : ""}</div>`).join("");
  const gmail = `https://mail.google.com/mail/u/?authuser=${encodeURIComponent(email || "")}#all/${encodeURIComponent(d.thread)}`;
  return `<div class="doc-open">
    <div class="doc-files">${files}${links}</div>
    <div class="actions"><button class="btn small" data-email="${esc(d.id)}">✉ ${esc(t("docs_email"))}</button>
      <a class="btn small" href="${gmail}" target="_blank" rel="noopener">${esc(t("docs_open_gmail"))} ↗</a></div>
    <div class="doc-mail" id="mail-${esc(d.id)}" hidden></div></div>`;
}

function wireDocList(view) {
  const D = S.docs;
  const repaint = () => { docToolsPaint(view); $("#docList", view).innerHTML = docListHtml(D.data); wireDocList(view); };
  $$("[data-tick]", view).forEach(cb => {
    cb.addEventListener("click", e => e.stopPropagation());
    cb.addEventListener("change", () => { if (cb.checked) D.sel.add(cb.dataset.tick); else D.sel.delete(cb.dataset.tick); repaint(); });
  });
  $$(".doc-tick", view).forEach(td => td.addEventListener("click", e => { if (e.target === td) { e.stopPropagation(); td.querySelector("input")?.click(); } }));
  $("#docTickAll", view)?.addEventListener("change", e => { D.sel = new Set(e.target.checked ? D.data.items.map(d => d.id) : []); repaint(); });
  $$(".doc-row", view).forEach(tr => tr.addEventListener("click", () => {
    D.open = D.open === tr.dataset.id ? "" : tr.dataset.id;
    $("#docList", view).innerHTML = docListHtml(D.data);
    wireDocList(view);
  }));
  $$("[data-sheet]", view).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); showSheet(view, b.dataset.sheet, b.dataset.name); }));
  $$("[data-email]", view).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); showEmail(view, b.dataset.email); }));
}

// an Excel / CSV file as a table (first 300 rows of each sheet)
async function showSheet(view, fid, name) {
  const box = $("#sheet-" + fid, view);
  if (!box) return;
  if (!box.hidden) { box.hidden = true; return; }
  box.hidden = false;
  box.innerHTML = `<div class="loading">${esc(t("loading"))}</div>`;
  try {
    if (!window.XLSX) throw new Error("Excel library not loaded");
    const res = await fetch(docFileUrl({ fid }), { credentials: "same-origin" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    const buf = await res.arrayBuffer();
    const wb = /\.csv$/i.test(name) ? XLSX.read(new TextDecoder().decode(buf), { type: "string" }) : XLSX.read(buf, { type: "array" });
    const LIMIT = 300;
    const draw = sheetName => {
      const rows = XLSX.utils.sheet_to_json(wb.Sheets[sheetName], { header: 1, raw: false, defval: "" }).filter(r => r.some(c => String(c).trim() !== ""));
      const width = Math.max(1, ...rows.slice(0, LIMIT).map(r => r.length));
      box.innerHTML = (wb.SheetNames.length > 1 ? `<div class="seg doc-sheets">${wb.SheetNames.map(s => `<button type="button" data-s="${esc(s)}" class="${s === sheetName ? "on" : ""}">${esc(s)}</button>`).join("")}</div>` : "") +
        `<div class="table-wrap doc-sheet-wrap"><table class="doc-xl"><tbody>${rows.slice(0, LIMIT).map((r, i) =>
          `<tr>${Array.from({ length: width }, (_, j) => `<${i ? "td" : "th"}>${esc(r[j] ?? "")}</${i ? "td" : "th"}>`).join("")}</tr>`).join("")}</tbody></table></div>` +
        (rows.length > LIMIT ? `<div class="muted small">${esc(t("docs_preview_more").replace("{n}", LIMIT))}</div>` : "");
      $$("[data-s]", box).forEach(b => b.addEventListener("click", e => { e.stopPropagation(); draw(b.dataset.s); }));
    };
    draw(wb.SheetNames[0]);
  } catch (e) { box.innerHTML = `<div class="notice bad">${esc(e.message)}</div>`; }
}

// the email itself, in a sandbox: no scripts, links open in a new tab
async function showEmail(view, id) {
  const box = $("#mail-" + id, view);
  if (!box) return;
  if (!box.hidden) { box.hidden = true; return; }
  box.hidden = false;
  box.innerHTML = `<div class="loading">${esc(t("docs_loading_email"))}</div>`;
  try {
    const r = await api("/docs/body?id=" + encodeURIComponent(id));
    const note = r.gone ? t("docs_email_gone") : r.offline ? t("docs_email_offline") : "";
    if (!r.html) { box.innerHTML = (note ? `<div class="notice">${esc(note)}</div>` : "") + `<pre class="doc-text">${esc(r.text || "")}</pre>`; return; }
    const frame = document.createElement("iframe");
    frame.className = "doc-frame";
    frame.setAttribute("sandbox", "allow-popups allow-popups-to-escape-sandbox");
    frame.setAttribute("referrerpolicy", "no-referrer");
    frame.srcdoc = `<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src https: data:; style-src 'unsafe-inline' https:; font-src https: data:"><base target="_blank">` + r.html;
    box.innerHTML = note ? `<div class="notice">${esc(note)}</div>` : "";
    box.appendChild(frame);
  } catch (e) { box.innerHTML = `<div class="notice bad">${esc(e.message)}</div>`; }
}

function demoApi(path, opts) {
  if (path.startsWith("/docs") || path.startsWith("/gmail")) return demoDocs(path, opts);
  const now = new Date();
  if (path.startsWith("/expenses")) {
    if (opts.method === "POST") return { ok: true };
    const d = todayISO();
    return { from: d, to: d, cards: {}, cash: { pending: 0, shifts: 1, error: "" }, rows: [
      { id: "bog:1", date: d, booked: d, amount: 85, kind: "card", bank: "BOG", account: "GE00BG0000000000000001", card: "BOG ••0000", to: "Shop", toKa: "მაღაზია", tin: "", purpose: "", rk: "c:SHOP", off: false, offBy: "" },
      { id: "tbc:2", date: d, booked: d, amount: 1250, kind: "transfer", bank: "TBC", account: "", card: "", to: "შპს მომწოდებელი", tin: "400000000", purpose: "პროდუქცია", rk: "t:400000000", off: false, offBy: "" },
      { id: "cash:3", date: d, time: "12:10", amount: 40, kind: "cash", bank: "Syrve", account: "Главная касса", card: "", to: "ბაზარი", reason: "Главная касса", who: "ნინო", counteragent: "", shift: 1, purpose: "ბაზარი", rk: "", off: false, offBy: "" },
    ] };
  }
  if (path.startsWith("/data/")) {
    const key = path.split("/")[2];
    if (opts.method === "PUT") return { ok: true };
    const samples = {
      fixed: { categories: [
        ["rent", 4500, 1], ["utilities", 1200, 10], ["internet", 90, 15], ["salaries", 18500, 5],
        ["program", 350, 20], ["cleaning", 600, 28], ["outsourcing", 800, 25],
      ].map(([k, a, dd], i) => ({ id: "f" + i, key: k, name: "", amount: a, dueDay: dd, comment: "", paid: i < 3 ? { [ymNow()]: true } : {}, items: [],
        ...(k === "salaries" ? { providers: [
          { id: "p1", name: "გიორგი ბერიძე", amount: 7000, iban: "GE00TB0000000000000001", pid: "01001010101", comment: "მზარეული", paid: { [ymNow()]: true }, files: [{ id: "demo1", name: "ხელშეკრულება.pdf", size: 182000, at: "" }] },
          { id: "p2", name: "ნინო კაპანაძე", amount: 6500, iban: "GE00BG0000000000000002", pid: "01001020202", comment: "", paid: {}, files: [] },
          { id: "p3", name: "შპს კლინ", amount: 5000, iban: "", pid: "405000111", comment: "", paid: {}, files: [] }] } : {}),
        ...(k === "rent" ? { providers: [{ id: "p4", name: "შპს ქონება", amount: 4500, iban: "GE00BG0000000000000003", pid: "405111222", comment: "", paid: { [ymNow()]: true },
          files: [{ id: "demo2", name: "იჯარა 2026.pdf", size: 2400000, at: "" }] }] } : {}) })) },
      variable: { entries: [
        { id: "v1", date: todayISO(), type: "goods", name: "Flour 00, 50kg", amount: 310, comment: "" },
        { id: "v2", date: todayISO(), type: "jars", name: "Pesto jars 250ml ×200", amount: 180, comment: "" },
        { id: "v3", date: ymNow() + "-03", type: "packaging", name: "Pizza boxes ×500", amount: 420, comment: "", paid: true },
        { id: "v4", date: ymNow() + "-02", type: "goods", name: "Mozzarella", amount: 1240, comment: "", paid: true },
      ] },
      ratings: { entries: [
        { id: "r1", date: ymShift(ymNow(), -1) + "-15", platform: "wolt", rating: 4.5, reviews: 812, comment: "" },
        { id: "r2", date: todayISO(), platform: "wolt", rating: 4.6, reviews: 845, comment: "" },
        { id: "r3", date: todayISO(), platform: "glovo", rating: 4.7, reviews: 214, comment: "" },
      ] },
      staff: { employees: [
        { id: "e1", name: "ნინო ბერიძე", role: "მზარეული", pay: "month", rate: 1800, pid: "01001012345", iban: "", from: ymShift(ymNow(), -1) + "-01", active: true, line: "f6" },
        { id: "e2", name: "გიორგი კაპანაძე", role: "მიმტანი", pay: "hour", rate: 9, pid: "", iban: "GE11TB0000000000000222", from: "", active: true },
        { id: "e3", name: "ანა ლომიძე", role: "პიცაიოლო", pay: "shift", rate: 90, pid: "", iban: "", from: "", active: true },
      ], shifts: [
        ...[1, 2, 3, 4, 6, 8, 9].map(dd => ({ id: "s1" + dd, emp: "e1", day: `${ymNow()}-${pad(dd)}`, from: "09:00", to: "17:00", ot: 0, note: "" })),
        ...[1, 3, 4, 5, 7].map(dd => ({ id: "s2" + dd, emp: "e2", day: `${ymNow()}-${pad(dd)}`, from: "16:00", to: "00:30", ot: dd === 3 ? 25 : 0, note: dd === 3 ? "დაგვიანებული დახურვა" : "" })),
        ...[2, 4, 6].map(dd => ({ id: "s3" + dd, emp: "e3", day: `${ymNow()}-${pad(dd)}`, from: "11:00", to: "23:00", ot: 0, note: "" })),
        { id: "st", emp: "e2", day: todayISO(), from: "12:00", to: "20:00", ot: 0, note: "" },
      ] },
      tasks: { daily: [
        { id: "d1", title: "Open checklist", assignee: "Nino", done: { [todayISO()]: true } },
        { id: "d2", title: "Check fridge temperatures", assignee: "Giorgi", done: {} },
        { id: "d3", title: "Count cash at close", assignee: "", done: {} },
      ], overall: [
        { id: "o1", title: "Renew Wolt menu photos", assignee: "Ana", due: ymNow() + "-30", done: false },
        { id: "o2", title: "Fix terrace lights", assignee: "", due: ymShift(ymNow(), -1) + "-20", done: false },
      ] },
    };
    return { value: samples[key] };
  }
  if (path.startsWith("/syrve/menu/recipes")) {
    const ids = (new URLSearchParams(path.split("?")[1] || "").get("ids") || "").split(",").filter(Boolean);
    const L = [["ფოკაჩა ნ/ფ", 0.25, "шт"], ["ნ/ ფ მორტადელა", 0.06, "кг"], ["სტრაჩატელა *", 0.04, "кг"], ["ნ/ფ ფისტა", 0.005, "кг"], ["ნ/ფ ბაზილიკი ნეტტო", 0.002, "кг"],
      ["მწვანე პესტოს სოუსი ნ/ფ", 0.01, "кг"], ["ზეითუნის ზეთი", 0.008, "л"], ["ქაღალდის ჩანთა / FOCACCERIA 26სმ", 0.5, "шт"], ["კრაფტის ფურცლები / Focacceria 600x400", 1, "шт"]];
    return { recipes: ids.map((id, i) => ({ id, name: "", lines: (id === "d4" ? [] : [L[0], ...L.slice(1 + (i % 3), 4 + (i % 3)), L[6], L[7], L[8]])
      .map(([name, qty, unit]) => ({ id: "p_" + name, name, qty, unit, semi: /ნ\s*\/\s*ფ/.test(name) })) })), recipesError: "" };
  }
  if (path.startsWith("/syrve/menu/products")) {
    const q = (new URLSearchParams(path.split("?")[1] || "").get("q") || "").toLowerCase();
    const all = [["p1", "მოცარელა", "GOODS", "კგ", 20], ["p2", "პარმეზანი", "GOODS", "კგ", 48], ["p3", "პესტო ნ/ფ", "PREPARED", "კგ", null], ["p4", "ზეითუნი", "GOODS", "კგ", null]];
    return { products: all.filter(x => x[1].toLowerCase().includes(q)).map(([id, name, type, unit, cost]) => ({ id, name, type, unit, cost })) };
  }
  if (path.startsWith("/syrve/menu/price")) return { id: "", cost: 31.5 };
  if (path.startsWith("/syrve/menu/dish")) {
    const leaf = (name, unit, qty, price) => ({ id: name, name, unit, qty, semi: false, unitCost: price, cost: Math.round(qty * price * 10000) / 10000, missing: false, children: [] });
    const semi = (name, unit, qty, children) => { const cost = children.reduce((a, c) => a + c.cost, 0); return { id: name, name, unit, qty, semi: true, unitCost: Math.round(cost / qty * 100) / 100, cost, missing: false, children }; };
    const tree = { children: [
      semi("ფოკაჩის ცომი", "კგ", 0.25, [leaf("ფქვილი 00", "კგ", 0.145, 2.8), leaf("წყალი", "ლ", 0.1, 0), leaf("ზეითუნის ზეთი", "ლ", 0.008, 18), leaf("საფუარი", "კგ", 0.002, 22), leaf("მარილი", "კგ", 0.004, 1.2)]),
      semi("ტომატის სოუსი", "კგ", 0.08, [leaf("პომიდორი (კონსერვი)", "კგ", 0.07, 6.5), leaf("ზეითუნის ზეთი", "ლ", 0.005, 18), leaf("რეჰანი", "კგ", 0.002, 40), leaf("მარილი", "კგ", 0.001, 1.2)]),
      leaf("მოცარელა", "კგ", 0.12, 20), leaf("რეჰანი", "კგ", 0.003, 40), leaf("ყუთი (შეფუთვა)", "ც", 1, 0.85)], missing: false };
    tree.cost = tree.children.reduce((a, c) => a + c.cost, 0);
    const by = new Map(); const walk = x => { if (x.semi) return x.children.forEach(walk); const y = by.get(x.name) || { name: x.name, unit: x.unit, qty: 0, cost: 0, missing: false }; y.qty += x.qty; y.cost += x.cost; by.set(x.name, y); }; tree.children.forEach(walk);
    const flat = [...by.values()].map(y => ({ ...y, unitCost: y.qty ? Math.round(y.cost / y.qty * 100) / 100 : null })).sort((a, b) => b.cost - a.cost);
    const dishId = new URLSearchParams(path.split("?")[1] || "").get("id") || "d1";
    return { id: dishId, name: "ფოკაჩა მარგარიტა", unit: "ც", sold: 41, rank: 2, price: 18, cost: 4.6, margin: 69.8, foodCostPct: 25.6, tree, flat,
      delivery: { wolt: { price: 22, now: 22, promo: 0, qty: 6, last: todayISO() }, glovo: { price: 22, now: 17.6, promo: 20, qty: 3, last: todayISO() } },
      sales: { byHour: [9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20].map((h, i) => ({ hour: h, qty: [1, 2, 3, 6, 7, 4, 2, 2, 3, 4, 5, 2][i], revenue: [1, 2, 3, 6, 7, 4, 2, 2, 3, 4, 5, 2][i] * 18 })), byDay: [] } };
  }
  if (path.startsWith("/syrve/menu/monthly")) {
    const count = path.includes("months=12") ? 12 : 6, list = Array.from({ length: count }, (_, i) => ymShift(ymNow(), i - count + 1));
    const dishes = [["d0", "ფოკაჩა კლასიკური", "ფოკაჩა", 12, 2.9], ["d1", "ფოკაჩა მარგარიტა", "ფოკაჩა", 18, 4.6], ["d4", "ლიმონათი", "სასმელი", 7, 1.4], ["d5", "ესპრესო", "ყავა", 5, 0.9]];
    const rows = list.flatMap((month, i) => dishes.map(([id, name, group, price, cost], k) => {
      const qty = 120 + ((i * 37 + k * 53) % 90) - k * 20;
      return { month, id, name, group, qty, revenue: qty * price, cost: Math.round(qty * cost * (1 + i * 0.02) * 100) / 100 };
    }));
    return { months: list, rows, vat: 0.18 };
  }
  if (path.startsWith("/syrve/menu")) {
    const rows = [["ფოკაჩა კლასიკური", "ფოკაჩა", 58, 12, 2.9], ["ფოკაჩა მარგარიტა", "ფოკაჩა", 41, 18, 4.6], ["ფოკაჩა როზმარინით", "ფოკაჩა", 33, 13, 3.1],
      ["ფოკაჩა პროშუტოთი", "ფოკაჩა", 21, 24, 8.9], ["ლიმონათი", "სასმელი", 19, 7, 1.4], ["ესპრესო", "ყავა", 16, 5, 0.9], ["ფოკაჩა ტრიუფელით", "ფოკაჩა", 6, 28, 13.5], ["ტირამისუ", "დესერტი", 0, 14, 4.2]];
    const dishes = rows.map(([name, group, sold, price, cost], i) => { const nv = price / 1.18; return { id: "d" + i, name, group, unit: "ც", type: "DISH", sold, revenue: sold * price, cost, costPartial: false, hasRecipe: i !== 4, delivery: i % 2 ? undefined : { wolt: { price: price + 4, now: price + 4, promo: 0, qty: 6, last: todayISO() }, glovo: { price: price + 4, now: Math.round((price + 4) * 80) / 100, promo: 20, qty: 3, last: todayISO() } },
      price, priceNoVat: Math.round(nv * 100) / 100, margin: Math.round((nv - cost) / nv * 1000) / 10, foodCostPct: Math.round(cost / price * 1000) / 10, rank: sold ? i + 1 : null }; });
    const qs = new URLSearchParams(path.split("?")[1] || ""), from = qs.get("from") || todayISO(), to = qs.get("to") || from;
    const salesDays = Math.round((new Date(to + "T12:00:00") - new Date(from + "T12:00:00")) / 864e5) + 1;
    return { dishes, salesDays, totals: { sold: dishes.reduce((a, d) => a + d.sold, 0), revenue: dishes.reduce((a, d) => a + d.revenue, 0) }, recipesError: "", costError: "" };
  }
  if (path.startsWith("/syrve/paytype")) {
    const name = decodeURIComponent((path.match(/name=([^&]*)/) || [])[1] || "");
    const b2b = name === "B2B";
    const orders = Array.from({ length: b2b ? 4 : 9 }, (_, i) => ({ day: todayISO(), num: String(120 - i), time: `${pad(20 - i)}:${pad((i * 13) % 60)}`,
      customer: b2b ? ["შპს კაფე ლილა", "შპს მზიური", "შპს კაფე ლილა", "შპს ბარი 12"][i] : "", cashier: ["ნინო", "გიორგი"][i % 2],
      sum: b2b ? [420, 186, 260, 95][i] : 20 + i * 7, items: b2b ? [{ name: "ფოკაჩა კლასიკური", qty: 12 - i * 2, sum: 120 }, { name: "ფოკაჩა როზმარინით", qty: 6, sum: 66 }] : [{ name: "ფოკაჩა", qty: 1, sum: 12 }],
      waybill: b2b ? [{ number: "0988938607", amount: 420 }, null, { number: "0988938655", amount: 250 }, { number: "0988938700", amount: 95 }][i] : undefined }));
    return { name, b2b, total: orders.reduce((a, o) => a + o.sum, 0), orders, waybillError: "", itemsError: "" };
  }
  if (path.startsWith("/syrve/writeoff")) {
    const qs = new URLSearchParams(path.split("?")[1] || ""), kind = qs.get("kind") || "spoiled";
    const name = { spoiled: "გაფუჭებული პროდუქცია", expired: "ვადაგასული პროდუქცია", marketing: "ჩამოწერა მარკეტინგი" }[kind];
    const acts = [{ num: "0512", at: todayISO() + "T23:00", store: "Основной склад", comment: "Создано на терминале Main Pos. Номер: 7123", sum: 12.6,
        items: [{ name: "ფოკაჩა კლასიკური", unit: "шт", amount: 2, sum: 4.2 }, { name: "სტრაჩატელა *", unit: "кг", amount: 0.12, sum: 8.4 }] },
      { num: "0509", at: todayISO() + "T15:40", store: "Основной склад", comment: "", sum: 5.8, items: [{ name: "რძე ჩვ *", unit: "л", amount: 2, sum: 5.8 }] }];
    return { kind, name, total: 18.4, acts };
  }
  if (path.startsWith("/syrve/live")) {
    const qs = new URLSearchParams(path.split("?")[1] || ""), from = qs.get("from") || todayISO(), to = qs.get("to") || from;
    const days = Math.round((new Date(to + "T12:00:00") - new Date(from + "T12:00:00")) / 864e5) + 1;
    const hrs = []; for (let h = 9; h <= (days > 1 ? 21 : Math.max(10, now.getHours())); h++) hrs.push({ hour: h, sum: days * Math.round(300 + Math.random() * 900 + (h >= 12 && h <= 14 ? 800 : 0) + (h >= 19 ? 900 : 0)) });
    // orders and income without marketing, for the average-order charts (one quiet hour without orders)
    hrs.forEach((h, i) => { h.orders = i === 1 ? 0 : Math.max(1, Math.round(h.sum / (30 + (h.hour % 5) * 4))); h.net = h.orders ? h.sum : 0; });
    const total = hrs.reduce((a, h) => a + h.sum, 0);
    return { date: todayISO(), total, orders: Math.round(total / 38), byPayType: [{ name: "Card", sum: Math.round(total * 0.6) }, { name: "Cash", sum: Math.round(total * 0.25) }, { name: "გადარიცხვები", sum: Math.round(total * 0.1) }, { name: "B2B", sum: total - Math.round(total * 0.6) - Math.round(total * 0.25) - Math.round(total * 0.1) }, { name: "მარკეტინგი", sum: 64, kind: "marketing" },
      { name: "გაფუჭებული პროდუქცია", sum: 18.4 * days, kind: "writeoff", wo: "spoiled", acts: 2 * days }, { name: "ვადაგასული პროდუქცია", sum: 9.5 * days, kind: "writeoff", wo: "expired", acts: days },
      { name: "ჩამოწერა მარკეტინგი", sum: 22.3 * days, kind: "writeoff", wo: "marketing", acts: 3 * days }], byHour: hrs,
      marketing: 64, writeoff: Math.round(50.2 * days * 100) / 100, income: Math.round((total + 64 + 50.2 * days) * 100) / 100,
      byDay: Array.from({ length: 27 }, (_, i) => { const sum = 1500 + Math.round(Math.sin(i) * 500 + 600); return { day: shiftDay(todayISO(), -i), sum, net: sum, orders: Math.round(sum / (36 + (i % 4) * 3)) }; }), salesDays: days, _at: Date.now() };
  }
  if (path.startsWith("/syrve/monthly")) {
    const months = []; for (let i = 11; i >= 0; i--) { const m = ymShift(ymNow(), -i); const inc = 52000 + Math.round(Math.sin(i) * 9000 + (11 - i) * 900); months.push({ month: m, income: i === 0 ? Math.round(inc * now.getDate() / 30) : inc, cash: Math.round(inc * 0.3), card: Math.round(inc * 0.7), credit: 0, cost: Math.round((i === 0 ? inc * now.getDate() / 30 : inc) * 0.31), writeoffs: { spoiled: 130.4 + i, expired: i % 3 ? 88.5 : 0, marketing: 240 + i * 7 } }); }
    const daily = { wolt: {}, glovo: {}, bolt: {} };
    for (let i = 0; i < 200; i++) { const d = shiftDay(todayISO(), -i); daily.wolt[d] = 520 + (i % 5) * 60; daily.glovo[d] = 120 + (i % 4) * 30; if (i % 3 === 0) daily.bolt[d] = 60 + (i % 7) * 8; }
    return { months, apps: daily };
  }
  if (path.startsWith("/salaries")) {
    const m = (k, dd) => `${ymShift(ymNow(), -k)}-${dd}`, seen = list => list.filter(x => x[1] <= todayISO()).sort((a, b) => b[1].localeCompare(a[1]));
    const person = (name, pid, ibans, list) => { const tx = seen(list.map(([k, dd, sum, bank], i) => [`${(bank || "BOG").toLowerCase()}:${pid}${i}`, m(k, dd), sum, bank || "BOG", "ხელფასი"])); return { name, pid, ibans, first: tx[tx.length - 1][1], last: tx[0][1], tx }; };
    return { bankFrom: m(8, "01"), syncAt: new Date().toISOString(), people: [
      person("ბერიძე ნინო", "01001012345", ["GE11BG0000000000000111"], [[0, "01", 900], [1, "12", 880], [1, "28", 920], [2, "12", 850], [2, "28", 870, "TBC"]]),
      person("კაპანაძე გიორგი", "01001020202", ["GE11TB0000000000000222"], [[1, "12", 640, "TBC"], [1, "28", 700, "TBC"]]),
      person("ლომიძე დავით", "01001030303", ["GE11BG0000000000000333"], [[1, "13", 560], [1, "28", 615]]),
      person("გელაშვილი მარიამ", "01001040404", ["GE11BG0000000000000444"], [[5, "12", 480], [5, "28", 530]]),
    ] };
  }
  if (path.startsWith("/apps")) return demoApps();
  if (path.startsWith("/syrve/debts")) {
    const r2 = x => Math.round(x * 100) / 100, d = n => shiftDay(todayISO(), -n);
    // demo accounts: transfers alternate between the two BOG accounts; one recipient pays from TBC; one account not read yet
    const ACC = ["GE53BG0000000609932170", "GE26BG0000000609932171"];
    const tx = (rk, who, list, how = "code") => list.map(([days, amount, purpose], i) => [`${rk.startsWith("i:GE29TB") ? "tbc" : "bog"}:${rk}:${i}`, d(days), amount, who, purpose, how, how === "dec" ? "rcp" : "", rk, "", "", "",
      rk.startsWith("i:GE29TB") ? "GE34TB7126636020100010" : i === 2 ? "" : ACC[i % 2]]);
    const wbs = (tin, list) => list.map(([days, amount], i) => [`0${tin.slice(0, 4)}${String(812 + i * 37)}`, d(days), amount, i % 4 === 0 ? 1 : 0]);
    // [code, name, waybills [daysAgo, amount], returns, transfers, payments outside the bank, debt confirmed]
    const spec = [
      ["204567891", "შპს ნიკორა", [[2, 2420.5], [9, 3100], [16, 3400], [23, 3500]], 0, [...tx("t:204567891", "შპს ნიკორა", [[5, 4000, "ზედნადები 0457812"], [19, 5000, "ოქტომბრის ზედნადებები"]]), ...tx("i:GE29TB0000000000000123", "შპს „ნიკორა“", [[12, 500, "ზედნადები"]], "name"),
        ["bog:c1", d(4), 120, "Nikora ••3094", "გადახდა - თანხა: GEL120.00; ობიექტი: Nikora, Tbilisi; MCC:5411", "card", "rcp", "c:NIKORA", "3094", "", "", "GE26BG0000000609932171"],
        ["bog:c0", d(9), 3100, "Nikora ••3094", "გადახდა - თანხა: GEL3100.00; ობიექტი: Nikora, Tbilisi; MCC:5411", "card", "tx", "c:NIKORA", "3094", "02045849", "", "GE26BG0000000609932171"]], [], ""],
      ["205123456", "შპს სანტე ჯი-ემ-თი პროდაქტს", [[3, 1780], [10, 2200], [17, 2200]], 60, [...tx("t:205123456", "Sante GMT Products", [[6, 2500, "invoice"], [20, 1500, "invoice"]]),
        ["bog:c8", d(10), 2200, "Sante GMT Products ••3094", "გადახდა - თანხა: GEL2200.00; ობიექტი: Sante GMT Products, Tbilisi", "cardauto", "", "c:SANTE GMT PRODUCTS", "3094", "02051849", "", "GE26BG0000000609932171"]], [], ""],
      ["400112233", "შპს ორი ნაბიჯი", [[4, 1200], [12, 1260], [25, 1000]], 0, [], [], ""],
      ["211334455", "შპს მეტრო", [[8, 890.4]], 0, [], [], todayISO()],
      ["01001012345", "ი/მ ნინო ფერმერი", [[11, 300]], 0, tx("t:01001012345", "ნინო ფერმერი", [[11, 300, "ბოსტნეული"], [3, 150, "ბოსტნეული"]]), [{ id: "m1", amount: 50, date: d(2), comment: "ნაღდი" }], ""],
    ];
    const name = { rk: "t:204999888", name: "შპს ორი ნაბიჯი ტრეიდი", tin: "204999888", iban: "", bank: "BOG", count: 3, amount: 1450, last: d(1), purpose: "ზედნადები #1017058856",
      tx: [["bog:x1", d(1), 650, "ზედნადები #1017058856"], ["bog:x2", d(9), 500, "ზედნადები"], ["bog:x3", d(21), 300, "ზედნადები"]] };
    // card payments waiting for the CEO („ბარათით“)
    const card = (id, days, amount, shop, shopKa, suggest, names = []) => ({ id, rk: "c:" + shop.toUpperCase(), date: d(days), buy: d(days), amount, shop, shopKa, last4: "3094", mcc: "5411",
      purpose: `გადახდა - თანხა: GEL${amount}; ობიექტი: ${shop}, Tbilisi`, count: 1, suggest, names });
    const openCards = [
      card("bog:c2", 8, 890.4, "Metro", "მეტრო", [{ tin: "211334455", name: "შპს მეტრო", num: "02113812", day: d(8), amount: 890.4, gap: 0 }]),
      card("bog:c3", 23, 1000, "Ori Nabiji", "ორი ნაბიჯი", [{ tin: "400112233", name: "შპს ორი ნაბიჯი", num: "04001886", day: d(25), amount: 1000, gap: 2 }]),
      card("bog:c4", 3, 156.14, "WFP.IT1", "", []),
      card("bog:c5", 1, 42.5, "Sante", "სანტე", [], [{ tin: "205123456", name: "შპს სანტე ჯი-ემ-თი პროდაქტს" }]),
    ];
    const cardOther = [{ rk: "c:DOMENEBI", name: "Domenebi", shopKa: "", last4: "3094", scope: "rcp", comment: "საიტის დომენი", count: 2, amount: 175, last: d(10),
      tx: [["bog:c6", d(10), 105, "Domenebi"], ["bog:c7", d(40), 70, "Domenebi"]] }];
    const suppliers = spec.map(([tin, nm, w, returns, transfers, manualList, debtOk]) => {
      const amount = r2(w.reduce((a, x) => a + x[1], 0)), paid = r2(transfers.reduce((a, x) => a + x[2], 0)), manual = r2(manualList.reduce((a, m) => a + m.amount, 0));
      const owed = r2(amount - returns - paid - manual);
      const versions = tin === "400112233" ? [{ rk: name.rk, name: name.name, tin: name.tin, amount: name.amount, count: name.count }] : [];
      return { tin, name: nm, n: w.length, nConfirmed: Math.ceil(w.length / 4), amount, returns, nReturns: returns ? 1 : 0, paid, manual,
        waybills: wbs(tin, w), transfers, manualList, owed, debtOk, none: !paid && !manual && owed > 0 && !debtOk, versions,
        cardWait: transfers.filter(x => x[5] === "card" && !x[9]).length, cards: openCards.filter(c => c.suggest.some(s => s.tin === tin)).length,
        cardN: transfers.filter(x => /^card/.test(x[5])).length, cardSum: r2(transfers.filter(x => /^card/.test(x[5])).reduce((a, x) => a + x[2], 0)),
        purpose: tin === "400112233" ? 1 : 0 };
    }).sort((a, b) => b.owed - a.owed);
    const sup = tin => suppliers.find(s => s.tin === tin);
    name.versions = [{ tin: "400112233", name: sup("400112233").name, amount: sup("400112233").amount, n: sup("400112233").n }];
    const sum = f => r2(suppliers.reduce((a, s) => a + f(s), 0));
    const group = (rk, nm, tin, iban, rows, extra = {}) => ({ rk, name: nm, tin, iban, bank: iban.includes("TB") ? "TBC" : "BOG", count: rows.length,
      amount: r2(rows.reduce((a, x) => a + x[1], 0)), last: d(rows[0][0]), purpose: rows[0][2], tx: rows.map(([days, amount, p], i) => [`${rk}:${i}`, d(days), amount, p]), ...extra });
    const other = [group("t:406111222", "შპს სახლი", "406111222", "", [[2, 1500, "ქირა ნოემბერი"], [32, 1500, "ქირა ოქტომბერი"]], { scope: "rcp", comment: "ქირა" })];
    return { total: sum(s => Math.max(0, s.owed)),
      totals: { waybills: sum(s => s.n), waybillSum: sum(s => s.amount), returns: sum(s => s.returns), paid: sum(s => s.paid), manual: sum(s => s.manual),
        suppliers: suppliers.length, owing: suppliers.filter(s => s.owed > 0).length },
      suppliers,
      noWaybill: { open: [group("i:GE33TB0000000000000003", "Giorgi Beridze", "", "GE33TB0000000000000003", [[6, 150, "transfer"], [14, 100, "transfer"]]),
          group("t:01017050319", "ი/მ ელენე რატიშვილი", "01017050319", "", [[1, 700, "მარკეტინგი"]])],
        wait: [group("t:405999111", "შპს ახალი პური", "405999111", "", [[2, 320, "პური"]], { scope: "rcp", code: "405999111" })],
        other, otherTotal: r2(other.reduce((a, g) => a + g.amount, 0)) },
      problems: { name: [name], none: suppliers.filter(s => s.none).map(s => ({ tin: s.tin, name: s.name, n: s.n, amount: s.amount, returns: s.returns, owed: s.owed, versions: s.versions, cards: s.cards, purpose: s.purpose })),
        purpose: [{ id: "bog:p1", rk: "t:01031005952", name: "დავით მახათაძე", tin: "01031005952", iban: "", date: d(4), amount: 1200, purpose: "საქვეანგარიშო შპს ორი ნაბიჯი",
          versions: [{ tin: "400112233", name: "შპს ორი ნაბიჯი", wb: { num: "04001812", day: d(4), gap: 0 } }] }] },
      cards: { open: openCards, other: cardOther, otherTotal: 175, openTotal: r2(openCards.reduce((a, c) => a + c.amount, 0)), paid: 2, paidTotal: 3220, waiting: 1, auto: 1, autoTotal: 2200 },
      over: suppliers.filter(s => s.owed < 0).map(s => ({ tin: s.tin, name: s.name, n: s.n, amount: s.amount, returns: s.returns, paid: s.paid, manual: s.manual, excess: r2(-s.owed) })),
      sellers: suppliers.map(s => ({ tin: s.tin, name: s.name })),
      waybills: { configured: true, from: "2026-03-01", months: 9, total: 9, pending: false, error: "", returnsKnown: true },
      bank: { configured: { bog: true, tbc: true }, settings: { historyFrom: "2026-03-01", bogAccounts: ["GE00BG0000000000000001"] }, lastSyncAt: new Date().toISOString(), errors: {}, cursors: {}, payments: 412, skipped: 39 } };
  }
  if (path.startsWith("/bank/")) return { ok: true, done: true };
  if (path.startsWith("/debts/waybill")) {
    const q = new URLSearchParams(path.split("?")[1]), a = Number(q.get("a")) || 0, r2 = x => Math.round(x * 100) / 100;
    if (q.get("n").endsWith("86")) throw new Error("waybill_not_found");
    const l1 = r2(a * 0.6), l2 = r2(a - l1);
    return { n: q.get("n"), amount: a, lines: [["მორტადელა „Levoni“ 1/2", 12, "კგ", r2(l1 / 12), l1], ["მოცარელა 2.5 კგ", 8, "ცალი", r2(l2 / 8), l2]] };
  }
  if (path.startsWith("/debts/")) return { ok: true };
  if (path.startsWith("/syrve/employees")) {
    const month = (path.match(/month=(\d{4}-\d{2})/) || [])[1] || ymNow();
    const people = ["Nino Beridze", "Giorgi Kapanadze", "Ana Lomidze", "Luka Tsiklauri", "Mariam Gelashvili", "Saba Abashidze"];
    const [y, m] = month.split("-").map(Number); const days = new Date(y, m, 0).getDate();
    const shifts = [];
    for (let dd = 1; dd <= days; dd++) people.forEach((p, i) => {
      if ((dd + i) % 3 === 0) return;
      const start = i % 2 ? "15:00" : "09:00", end = i % 2 ? "23:00" : "17:00";
      shifts.push({ employeeId: "e" + i, name: p, from: `${month}-${pad(dd)}T${start}:00+04:00`, to: `${month}-${pad(dd)}T${end}:00+04:00`, department: "" });
    });
    const attendance = shifts.filter(s => s.from.slice(0, 10) === todayISO() && s.from.slice(11, 16) === "09:00")
      .map(s => ({ employeeId: s.employeeId, name: s.name, from: s.from.replace("09:00", "08:55"), to: "" }));
    return { month, today: todayISO(), shifts, attendance };
  }
  return {};
}

// Documents demo: three sample reports (files can't open in the demo)
function demoDocs(path, opts) {
  if (path.startsWith("/docs/body")) return { html: "<div style='font-family:sans-serif;padding:16px'><h2 style='color:#009de0'>Wolt</h2><p>გამარჯობა, შპს ფოკაჩერია</p><p>გადახდის შეჯამება არჩეული პერიოდისთვის ახლა მზადაა.</p></div>", text: "" };
  if (path.startsWith("/docs/settings")) return { ok: true, ...(opts?.body || {}), to: (opts?.body || {}).to || ["zizigig@gmail.com"], auto: !!(opts?.body || {}).auto };
  if (path.startsWith("/docs/queue")) return { ok: true, added: ((opts?.body || {}).ids || []).length };
  if (!path.startsWith("/docs?") && path !== "/docs") return { ok: true, pending: 0, added: 0 };
  const day = k => { const d = new Date(); d.setDate(d.getDate() - k); return d.toISOString(); };
  const items = [
    { id: "a1", thread: "a1", src: "wolt", subject: "Focacceria - Wolt payout report 06/12/2026 - 11/12/2026", from: "Wolt <info@wolt.com>", date: day(4), day: day(4).slice(0, 10),
      period: { from: "2026-12-06", to: "2026-12-11" }, files: [{ fid: "0".repeat(32), name: "payout_report.pdf", type: "application/pdf", size: 84000 }], links: [], snippet: "ანაზღაურების რეპორტი 06/12/2026 - 10/12/2026 გამარჯობა, შპს ფოკაჩერია" },
    { id: "b2", thread: "b2", src: "glovo", subject: "GLOVO GEORGIA - Invoicing Report GE-FVR260215494", from: "no-reply@glovoapp.com", date: day(12), day: day(12).slice(0, 10), period: null,
      files: [{ fid: "1".repeat(32), name: "Invoice-GE-FVR260215494.pdf", type: "application/pdf", size: 41000 }, { fid: "2".repeat(32), name: "orders-GE-FVR260215494.xlsx", type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", size: 23000 }], links: [], snippet: "Invoicing Report" },
    { id: "c3", thread: "c3", src: "bolt", subject: "ყოველკვირეული ანგარიში Bolt Food-სგან", from: "Bolt Operations OÜ <info@bolt.eu>", date: day(29), day: day(29).slice(0, 10), period: null,
      files: [{ fid: "3".repeat(32), name: "Bolt Food weekly.xlsx", type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", size: 19000, label: "ყოველკვირეული ანგარიშის გადმოწერა: XLSX" }],
      links: [{ label: "ყოველკვირეული ანგარიშის გადმოწერა: CSV", url: "https://bolt.eu/", note: "" }, { label: "ყოველკვირეული ანგარიშის გადმოწერა: PDF", url: "https://bolt.eu/", note: "login" }], snippet: "ქვემოთ იხილეთ Bolt Food ყოველკვირეული ანგარიში" },
  ];
  items.forEach((d, i) => { d.out = i === 0 ? "wait" : i === 1 ? "sent" : ""; d.sentAt = i === 1 ? day(1) : ""; d.sendErr = ""; });
  const q = new URLSearchParams(path.split("?")[1] || "");
  const src = q.get("src") || "", words = (q.get("q") || "").toLowerCase();
  const inRange = items.filter(d => (!q.get("from") || d.day >= q.get("from")) && (!q.get("to") || d.day <= q.get("to")));
  const shown = inRange.filter(d => (!src || d.src === src) && (!words || (d.subject + " " + d.snippet + " " + d.files.map(f => f.name).join(" ")).toLowerCase().includes(words)));
  const outBox = q.get("box") === "out";
  const shown2 = outBox ? shown.filter(d => d.out === "wait") : shown;
  return { configured: true, connected: true, broken: false, email: "demo@gmail.com", box: outBox ? "out" : "all",
    boxes: { all: items.length, out: items.filter(d => d.out === "wait").length },
    send: { to: ["zizigig@gmail.com"], auto: false, since: "2026-12-15", canSend: true },
    sync: { runAt: new Date().toISOString(), error: "", pending: 0, capped: false, total: items.length },
    counts: { all: inRange.length, wolt: inRange.filter(d => d.src === "wolt").length, glovo: inRange.filter(d => d.src === "glovo").length, bolt: inRange.filter(d => d.src === "bolt").length },
    items: shown2 };
}

// ====================== boot ======================
function boot() {
  $("#langBtn").addEventListener("click", () => { S.lang = S.lang === "ka" ? "en" : "ka"; store.set("dash_lang", S.lang); route(); });
  $("#logoutBtn").addEventListener("click", logout);
  $("#loginForm").addEventListener("submit", async e => {
    e.preventDefault();
    const err = $("#loginErr"); err.hidden = true;
    if (DEMO) { showApp(); return; }
    const { res, body } = await request("/api/login", { method: "POST", body: { role, password: $("#loginPass").value } });
    if (res.ok) { $("#loginPass").value = ""; body.mustChange ? showNewPassword() : enter().catch(showApp); return; }
    const code = body.error;
    err.textContent = code === "wrong" ? t("wrong_password") : code === "too_many" ? t("too_many") : code === "not_set" ? t("not_set") : (code || "HTTP " + res.status);
    err.hidden = false;
  });
  $$("#loginRoles button").forEach(b => b.addEventListener("click", () => { pickRole(b.dataset.role); $("#loginErr").hidden = true; $("#loginPass").focus(); }));
  $("#pwLogout").addEventListener("click", logout);
  $("#pwForm").addEventListener("submit", async e => {
    e.preventDefault();
    const f = e.target.elements, say = code => { const p = $("#pwErr"); p.textContent = t(code); p.hidden = false; };
    $("#pwErr").hidden = true;
    if (f.new.value !== f.again.value) return say("pw_mismatch");
    const { res, body } = await request("/api/password", { method: "POST", body: { current: f.current.value, new: f.new.value } });
    if (res.ok) { e.target.reset(); $("#pwForm").hidden = true; enter().catch(showApp); return; }
    if (res.status === 401) return showLogin();
    say(body.error === "too_many" ? "too_many" : ["wrong", "too_short", "too_long", "same"].includes(body.error) ? "pw_" + body.error : "save_failed");
  });
  window.addEventListener("hashchange", () => { if (!$("#app").hidden) route(); });
  if (DEMO) { showApp(); return; }
  request("/api/session").then(({ body }) => (body.authed ? enter() : showLogin())).catch(() => showLogin());
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
