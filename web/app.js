// Built from src/app.jsx — edit that file, not this one.
const {
  useState,
  useEffect,
  useRef,
  useMemo,
  useCallback
} = React;
const T = {
  ka: {
    appSub: "PriceCheck",
    navMain: "მთავარი",
    navDashboard: "დეშბორდი",
    tabs: {
      products: "პროდუქტები",
      semi: "ნახევარფაბრიკატები",
      distributors: "დისტრიბუცია",
      bazaar: "ბაზარი",
      orders: "შეკვეთები",
      storage: "საწყობი",
      report: "რეპორტი",
      mistakes: "შეცდომები",
      debts: "ვალები",
      history: "ისტორია"
    },
    sync: {
      ok: "✓ სინქრ.",
      saving: "ინახება…",
      error: "⚠ კავშირი"
    },
    search: "ძებნა…",
    searchProduct: "პროდუქტის ძებნა…",
    allCats: "ყველა კატეგ.",
    allSuppliers: "ყველა მომწ.",
    allTypes: "ყველა ტიპი",
    all: "ყველა",
    typeDistributor: "დისტრიბუცია",
    typeBazaar: "ბაზარი",
    add: "+ დამატება",
    csv: "↓ CSV",
    edit: "რედაქტირება",
    col: {
      n: "#",
      cat: "კატ.",
      name: "დასახელება",
      code: "rs.ge კოდი",
      supplier: "მომწოდებელი",
      contact: "კონტაქტი",
      size: "ზომა",
      netSize: "ზომა (ნეტო)",
      price: "ფასი ₾",
      unitPrice: "ერთეულის ფასი",
      comment: "კომ."
    },
    kpi: {
      products: "პროდუქტი",
      suppliers: "მომწოდებელი",
      avgPrice: "საშ. ფასი",
      alternatives: "ალტერნატივა",
      priceKnown: "ფასი ცნობ.",
      priceUnknown: "ფასი უცნობ.",
      open: "ღია შეცდომა",
      sentToDistributor: "გაგზავნილი მომწ.",
      resolved: "მოგვარებული",
      openAmount: "ღია თანხა",
      total: "სულ ჩანაწერი",
      approved: "დადასტურებული",
      sentToAccountant: "ბუღალტერთან გაგზ.",
      ordersReceived: "მიღებული შეკვეთა"
    },
    noProducts: "პროდუქტები არ მოიძებნა",
    noProductsYet: "პროდუქტები ჯერ არ არის — დაამატეთ „+ დამატება“-თი.",
    noSuppliers: "მომწოდებლები ჯერ არ არის",
    bazaarEmpty: "ბაზრის მომწოდებლები ჯერ არ არის — დაამატეთ „+ დამატება“-თი.",
    alt: "ალტ.",
    bazaarTag: "ბაზარი",
    order: "შეკვეთა",
    clear: "გასუფთავება",
    clearConfirm: "გავასუფთავოთ მთელი შეკვეთა?",
    orderEmpty: "პროდუქტი არ არის დამატებული",
    orderHint: "დააჭირეთ „+“-ს პროდუქტის დასამატებლად, ან თანამშრომელმა დაწეროს სია Telegram-ის ჯგუფში.",
    positions: n => `${n} პოზ.`,
    qty: "რაოდ.",
    unit: "ერთ.",
    commentPh: "კომენტ…",
    whatsappTo: s => `WhatsApp — ${s}`,
    noPhone: "ნომერი არ არის — WhatsApp-ში კონტაქტს თავად აირჩევთ",
    received: "მივიღე — ისტორიაში გადატანა",
    receivedConfirm: s => `${s}: პროდუქტები მიღებულია? ისინი ისტორიაში გადავა.`,
    sentAt: d => `✓ გაგზავნილია ${d}`,
    resend: "შეიცვალა — გააგზავნეთ ხელახლა",
    estTotal: "სავარაუდო ჯამი",
    fromTelegram: "Telegram",
    deleted: "წაშლილი პროდუქტი",
    waybillNo: n => `ზედნადები № ${n}`,
    checkedBy: "შეამოწმა",
    reason: "მიზეზი",
    noReason: "მიზეზი ჯერ არ არის დაწერილი",
    lines: n => `პოზიციები (${n})`,
    sendDistributor: "მომწოდებელთან გაგზავნა",
    sendAccountant: "ბუღალტერთან გაგზავნა",
    sendAgain: "ხელახლა გაგზავნა",
    markResolved: "✓ მოგვარებულია",
    reopen: "↩ ხელახლა გახსნა",
    resolveConfirm: "მოინიშნოს მოგვარებულად? გადავა ისტორიაში.",
    mistakesEmpty: "შეცდომები არ არის ",
    historyEmpty: "ისტორია ცარიელია",
    status: {
      approved: "დადასტურებული",
      rejected: "ღია",
      resolved: "მოგვარებული შეცდომა",
      received: "მიღებული შეკვეთა"
    },
    allStatuses: "ყველა სტატუსი",
    orderReceivedTitle: s => `შეკვეთა მიღებულია — ${s}`,
    receivedFromOrder: "შეკვეთიდან მიღებული",
    distributorSent: d => `✓ მომწოდებელს გაეგზავნა ${d}`,
    accountantSent: d => `✓ ბუღალტერს გაეგზავნა ${d}`,
    lineStatus: {
      ok: "ემთხვევა",
      high: "ძვირი",
      low: "იაფი",
      unknown: "ბაზაში არ არის",
      noprice: "ფასი არ არის"
    },
    base: "ბაზა",
    debtsTitle: "ვალები",
    debtsSoon: "ეს განყოფილება მალე დაემატება.",
    newProduct: "ახალი პროდუქტი",
    editProduct: "პროდუქტის რედაქტირება",
    f: {
      type: "ტიპი",
      category: "კატეგორია",
      name: "დასახელება",
      nameRs: "დასახელება rs.ge-ზე",
      code: "rs.ge კოდი",
      supplier: "მომწოდებელი",
      contactName: "საკონტაქტო პირი",
      phone: "ტელეფონი (WhatsApp)",
      size: "ზომა",
      netSize: "ზომა (ნეტო)",
      price: "ფასი ₾",
      altSupplier: "ალტ. მომწოდებელი",
      comment: "კომენტარი"
    },
    nameRequired: "დასახელება აუცილებელია",
    delete: "წაშლა",
    deleteConfirm: n => `წავშალოთ „${n}“?`,
    cancel: "გაუქმება",
    save: "შენახვა",
    saved: "✓ შენახულია",
    saveFailed: "შენახვა ვერ მოხერხდა. სცადეთ თავიდან.",
    settings: "პარამეტრები",
    accountant: "ბუღალტერი",
    accountantPhone: "ბუღალტრის WhatsApp ნომერი",
    accountantHint: "დადასტურებული ზედნადები ამ ნომერზე იგზავნება ისტორიიდან.",
    language: "ენა",
    systemStatus: "სისტემის მდგომარეობა",
    statusLabels: {
      storage: "მონაცემთა საცავი",
      telegramBot: "Telegram ბოტი",
      rsgeLogin: "rs.ge კავშირი",
      gemini: "ფოტოს ამოკითხვა (Gemini)",
      ceoRegistered: "დირექტორი დარეგისტრირებულია",
      passwordSet: "პაროლი დაყენებულია"
    },
    botHelp: "Telegram ბოტის ბრძანებები",
    botHelpText: ["ჯგუფში: ზედნადების ფოტო ან ნომერი — შემოწმება", "ჯგუფში: სია, თითო პროდუქტი ცალკე ხაზზე (მაგ. „რუკოლა 2კგ“) — შეკვეთაში დამატება", "დირექტორის პირად ჩატში: /password ახალი_პაროლი — საიტის პაროლის შეცვლა", "ნებისმიერ ჯგუფში: /chatid — ჯგუფის ID"],
    logout: "გამოსვლა",
    close: "დახურვა",
    loginTitle: "შესვლა",
    roles: { ceo: "დირექტორი", manager: "მენეჯერი" },
    whoLogsIn: "ვინ შედის",
    pwTitle: "ახალი პაროლი",
    pwWhy: "გაგრძელებამდე აირჩიეთ პირადი პაროლი, მინიმუმ 12 სიმბოლო. ის მხოლოდ თქვენ უნდა იცოდეთ.",
    pwCurrent: "ამჟამინდელი პაროლი",
    pwNew: "ახალი პაროლი",
    pwAgain: "გაიმეორეთ ახალი პაროლი",
    pwChange: "პაროლის შეცვლა",
    pwErr: { wrong: "ამჟამინდელი პაროლი არასწორია", too_short: "პაროლი მინიმუმ 12 სიმბოლო უნდა იყოს", too_long: "პაროლი ძალიან გრძელია", same: "ახალი პაროლი ძველისგან უნდა განსხვავდებოდეს", mismatch: "ახალი პაროლები არ ემთხვევა", bad_name: "ჩაწერეთ სახელი", manager_exists: "ერთი მენეჯერი უკვე ჩართულია. ჯერ ის გამორთეთ." },
    account: "ანგარიში",
    users: "მომხმარებლები",
    usersHint: "მენეჯერი შედის საკუთარი პაროლით. პირველ პაროლს თქვენ აძლევთ და მენეჯერი მას პირველივე შესვლისას შეცვლის.",
    userName: "სახელი",
    firstPassword: "პირველი პაროლი (მინიმუმ 12 სიმბოლო)",
    addManager: "მენეჯერის დამატება",
    newPassword: "ახალი პაროლის მიცემა",
    turnOff: "გამორთვა",
    turnOn: "ჩართვა",
    turnOffConfirm: n => `გამოირთოს „${n}“? ყველა მოწყობილობიდან მაშინვე გამოვა.`,
    isOff: "გამორთულია",
    mustChange: "პაროლი ჯერ არ შეუცვლია",
    conflict: "ეს პროდუქტი ამასობაში სხვამ შეცვალა. თქვენი ვერსიის შესანახად კიდევ ერთხელ დააჭირეთ, ან დახურეთ ფანჯარა ახალი ვერსიის სანახავად.",
    password: "პაროლი",
    login: "შესვლა",
    wrongPassword: "პაროლი არასწორია",
    tooMany: "ძალიან ბევრი მცდელობა — სცადეთ 15 წუთში",
    notSet: "პაროლი ჯერ არ არის დაყენებული. დირექტორმა ბოტს პირად ჩატში უნდა გაუგზავნოს: /password ახალი_პაროლი",
    connError: "კავშირის შეცდომა — სცადეთ თავიდან",
    loading: "იტვირთება…",
    stock: {
      search: "პროდუქტის ძებნა…",
      all: "ყველა",
      low: "იწურება",
      withMin: "მინიმუმით",
      allStores: "ყველა საწყობი",
      onlyDiff: "მხოლოდ სხვაობით",
      onlySame: "მხოლოდ ემთხვევა",
      prioNames: {
        red: "მაღალი პრიორიტეტი",
        yellow: "საშუალო პრიორიტეტი",
        cyan: "დაბალი პრიორიტეტი"
      },
      refresh: "↻ განახლება",
      views: {
        compare: "შედარება",
        syrve: "Syrve",
        my: "MyStorage"
      },
      col: {
        prio: "პრიორიტეტი",
        name: "პროდუქტი",
        syrve: "Syrve",
        min: "მინიმუმი",
        inv: "ინვენტ. სხვაობა",
        status: "სტატუსი",
        diff: "სხვაობა",
        same: "ემთხვევა"
      },
      kpi: {
        products: "პროდუქტი",
        low: "იწურება",
        lastInv: "ბოლო ინვენტარიზაცია",
        asOf: "Syrve განახლდა",
        endOfDay: "ნაშთი დღის ბოლოს",
        match: "Syrve / MyStorage",
        since: d => `MyStorage ${d}-დან`
      },
      today: "დღეს",
      yesterday: "გუშინ",
      date: "თარიღი",
      pastNote: "წარსული დღე: Syrve-ს ნაშთი ამ დღის ბოლოს (როგორც Syrve Office-ის „Stock balance“). MyStorage, მინიმუმი და შეტყობინებები მხოლოდ დღევანდელზეა.",
      noInv: "2 თვეში არ ყოფილა",
      invDoc: (n, c) => `${n ? "№ " + n + " · " : ""}${c} პოზიციაში სხვაობა`,
      myHint: "MyStorage — ჩვენი საწყობი. ახალი რიცხვის ჩაწერა ხელით ცვლილებაა: ისტორიაში ინახება (როდის, რა იყო, რა გახდა).",
      diffHint: "MyStorage − Syrve (ყველა საწყობი ერთად).",
      sameHint: "✓ — MyStorage და Syrve ერთნაირია; ✗ — განსხვავდება.",
      sameYes: "ემთხვევა",
      sameNo: "არ ემთხვევა",
      notStarted: "MyStorage ჯერ არ დაწყებულა — ის პირველი Excel-ის ინვენტარიზაციით იწყება.",
      minHint: "როცა MyStorage (თუ პროდუქტი ჯერ არ ითვლება — Syrve) მინიმუმამდე ჩამოვა, ბოტი Telegram-ის ჯგუფში შეტყობინებას გაგზავნის.",
      alarm: {
        open: "გაგზავნილია",
        approved: "შეკვეთილი",
        rejected: "უარყოფილი",
        low: "იწურება"
      },
      linked: "შეკვეთაში:",
      autoLinked: "ავტომ.",
      noLink: "PriceCheck-თან არ არის დაკავშირებული",
      autoOpt: "— ავტომატურად —",
      unlinkOpt: "— არ დაკავშირდეს —",
      changeLink: "შეცვლა",
      noGroup: "Telegram-ის ჯგუფი მითითებული არ არის. თანამშრომლების ჯგუფში გაგზავნეთ /chatid და მიღებული ნომერი პარამეტრებში GROUP_CHAT_ID-ად ჩაწერეთ.",
      invError: "ინვენტარიზაციის მონაცემი ვერ წავიკითხე: ",
      error: "Syrve-დან მონაცემი ვერ მივიღე: ",
      showing: (a, b) => `ნაჩვენებია ${a} / ${b} — დააზუსტეთ ძებნა`,
      empty: "პროდუქტები არ მოიძებნა",
      my: {
        open: "მოძრაობები",
        kpi: {
          start: "MyStorage დაიწყო",
          startNote: "პირველი ინვენტარიზაციით",
          notStarted: "ჯერ არ დაწყებულა",
          counted: "ითვლება",
          lastTake: "ბოლო ინვენტარიზაცია",
          unlinked: "დაუკავშირებელი ზედნადების ხაზი"
        },
        show: "ნახვა",
        startTitle: "MyStorage-ის დასაწყებად:",
        startSteps: ["„Excel“ — ჩამოტვირთეთ ფაილი (ყველა პროდუქტი, Syrve-ს რაოდენობით).", "დათვლისას შეავსეთ სვეტი „ფაქტიური“ (ცარიელი = არ დათვლილა).", "„⬆ ინვენტარიზაციის ატვირთვა“ — აირჩიეთ ფაილი (ჩვენი ⬇ Excel ან Syrve-ის ინვენტარიზაციის ფორმა), დათვლის თარიღი და „გახსნამდე“ / „დახურვის შემდეგ“."],
        syrveError: "Syrve-დან გაყიდვები / ჩამოწერები ვერ წავიკითხე: ",
        incomplete: "მარაგი არასრულია: გაყიდვები ჯერ არ არის გამოკლებული, ამიტომ შესწორება და ინვენტარიზაციის ატვირთვა დროებით შეჩერებულია.",
        incompleteTag: "არასრული",
        export: "Excel",
        import: "ინვენტარიზაციის ატვირთვა",
        history: "ისტორია",
        onlyCounted: "მხოლოდ დათვლილი",
        onlyNot: "ჯერ არ ითვლება",
        parts: {
          base: "ინვენტარიზაციით",
          in: "+ ზედნადები",
          buy: "+ ბაზარი",
          cook: "± მომზადება",
          sale: "− გაყიდვა",
          wo: "− ჩამოწერა",
          edit: "± ხელით"
        },
        subs: {
          stock: "ნაშთი",
          buys: "ბაზარი",
          cooks: "მომზადებული"
        },
        unlinkedTg: n => `Telegram-ის ${n} ხაზი ვერ ვიცანი — დააკავშირეთ „ბაზარში“ / „მომზადებულში“.`,
        col: {
          lastIn: "ბოლო შემოსვლა",
          date: "თარიღი",
          move: "მოძრაობა",
          detail: "დეტალი",
          change: "ცვლილება",
          after: "ნაშთი",
          product: "პროდუქტი",
          counted: "ფაქტიური",
          diff: "სხვაობა",
          file: "ფაილი",
          rows: "ხაზი",
          take: "ინვენტარიზაცია",
          other: "იყო",
          confirmed: "დადასტურდა",
          was: "იყო",
          now: "გახდა",
          waybill: "ზედნადები",
          seller: "მომწოდებელი",
          rsName: "rs.ge დასახელება",
          qty: "რაოდ.",
          exp: "ვადა"
        },
        kinds: {
          start: "ინვენტარიზაცია",
          in: "ზედნადები",
          buy: "ბაზარი",
          cook: "მომზადდა",
          used: "მომზადებაში",
          sale: "გაყიდვა",
          wo: "ჩამოწერა",
          edit: "ხელით"
        },
        moveNote: {
          start: "საწყისი ნაშთი (დათვლილი)",
          sale: "Syrve: დღის გაყიდვები რეცეპტით",
          wo: "Syrve: ჩამოწერის აქტები",
          semiSale: "დღის გაყიდვები — ნ/ფ თვითონ (Syrve-ის ინგრედიენტების ნაცვლად)"
        },
        usedFor: n => `${n}-ის მოსამზადებლად`,
        how: {
          size: "ზომით",
          learned: "Syrve-დან",
          pc: "1:1",
          unit: ""
        },
        warn: n => `⚠ ${n} ზედნადების ხაზი ერთეულში ვერ გადავიყვანე და არ ითვლება — შეავსეთ „ზომა (ნეტო)“ პროდუქტებში.`,
        warnLine: "ერთეულში ვერ გადავიყვანე — შეავსეთ „ზომა (ნეტო)“ პროდუქტებში",
        period: "პერიოდი:",
        noMoves: "ამ პერიოდში მოძრაობა არ არის.",
        notStartedItem: "MyStorage ჯერ არ დაწყებულა — მოძრაობები პირველი ინვენტარიზაციის შემდეგ ჩანს.",
        fromTake: d => `ინვენტარიზაცია ${d}`,
        prods: "PriceCheck-ის პროდუქტები, რომელთა დადასტურებული ზედნადებებიც აქ ემატება:",
        noProds: "პროდუქტი არ არის დაკავშირებული — ზედნადებები არ ემატება.",
        add: "+ პროდუქტი",
        remove: "მოხსნა",
        noCode: "კოდი არ აქვს",
        missSyrve: "სხვაობა Syrve-სთან",
        missMy: "სხვაობა MyStorage-სთან",
        takeOf: (d, m) => `ინვენტარიზაცია ${d} (${m})`,
        modes: {
          open: "გახსნამდე",
          close: "დახურვის შემდეგ"
        },
        confirm: "დადასტურება",
        confirmAll: "ყველას დადასტურება",
        fix: "= ფაქტიური",
        fixHint: "MyStorage-ს ხელით ასწორებს დათვლილ რაოდენობაზე (ისტორიაში ჩაიწერება) და ხაზს ადასტურებს.",
        unlinkedTitle: "დადასტურებული ზედნადებების ხაზები, რომლებიც არც ერთ პროდუქტს არ ემატება",
        unlinkedNote: "დააკავშირეთ: საწყობის პროდუქტზე ▸ → „+ პროდუქტი“ (PriceCheck-ის პროდუქტს სწორი კოდი და მომწოდებელი უნდა ჰქონდეს).",
        hist: {
          takes: "ინვენტარიზაციები",
          noTakes: "ჯერ არ ატვირთულა",
          archived: "დადასტურებული სხვაობები",
          noArchived: "ჯერ არაფერი",
          edits: "ხელით ცვლილებები",
          noEdits: "ჯერ არაფერი"
        },
        startTag: "დასაწყისი",
        importedAt: "აიტვირთა",
        del: "წაშლა",
        missRows: n => `${n} ხაზი ვერ ვიცანი`,
        deleteFirst: "ეს პირველი ინვენტარიზაციაა — წაშლის შემდეგ MyStorage თავიდან დაიწყება (ხელით ცვლილებებიც წაიშლება). წავშალო?",
        deleteOne: d => `წავშალო ინვენტარიზაცია ${d}?`,
        importTitle: "ინვენტარიზაციის ატვირთვა",
        importFirst: "პირველი ინვენტარიზაცია: დათვლილი რაოდენობა გახდება MyStorage-ის საწყისი ნაშთი. ჩვენს ⬇ Excel-ში ცარიელი „ფაქტიური“ = პროდუქტი ჯერ არ ითვლება; Syrve-ის ინვენტარიზაციის ფორმაში ცარიელი = 0.",
        importLater: "MyStorage არ შეიცვლება — ნახავთ სხვაობებს Syrve-სთან და MyStorage-სთან ცალ-ცალკე; „დადასტურება“ მათ ისტორიაში გადაიტანს.",
        file: "Excel-ის ფაილი",
        countDay: "დათვლის თარიღი",
        readRows: (a, b) => `წაკითხულია ${a} ხაზი, დათვლილი — ${b}`,
        formNote: n => `Syrve-ის ინვენტარიზაციის ფორმა (${n} ფურცელი) — ცარიელი „ფაქტიური ნაშთი“ = 0.`,
        dateFromFile: "თარიღი ფაილიდან აიღო — საჭიროების შემთხვევაში შეცვალეთ.",
        fileKept: "ფაილი ინვენტარიზაციასთან ერთად შეინახება.",
        download: "ჩამოტვირთვა",
        cancel: "გაუქმება",
        doImport: "ატვირთვა",
        note: "MyStorage = ინვენტარიზაცია + Telegram-ში დადასტურებული ზედნადებები + ბაზარი („მივიღეთ:“) ± მომზადებული ნახევარფაბრიკატები („მოვამზადეთ:“ — ემატება, მისი ინგრედიენტები აკლდება) − Syrve-ის გაყიდვები (რეცეპტით; ჩვენ მიერ თვლილი ნ/ფ აკლდება თვითონ) − Syrve-ის ჩამოწერის აქტები ± ხელით ცვლილებები.",
        tg: {
          periods: {
            week: "კვირა",
            month: "თვე",
            year: "წელი"
          },
          prevNote: "შედარება — წინა იგივე სიგრძის პერიოდთან",
          kpi: {
            buys: "შესყიდვა",
            spent: "დაიხარჯა",
            vsPrev: "წინასთან:",
            products: "პროდუქტი",
            batches: "მომზადება",
            cookCost: "თვითღირებულება",
            semis: "ნ/ფ მომზადდა"
          },
          col: {
            bought: "შეძენილი",
            spent: "თანხა",
            avg: "საშ. ფასი",
            prev: "წინა პერიოდი",
            change: "ცვლილება",
            by: "ვინ",
            written: "ჩატში ეწერა",
            unitPrice: "ერთეულის ფასი",
            kind: "ტიპი",
            link: "რომელი პროდუქტია",
            cooked: "მომზადდა",
            costUnit: "თვითღირ. ერთეულზე",
            shelf: "ვარგისიანობა",
            lastBatch: "ბოლო მომზადება",
            ingredient: "ინგრედიენტი",
            used: "გამოყენდა",
            cost: "ღირებულება",
            priceFrom: "ფასი საიდან"
          },
          kinds: {
            buy: "ბაზარი",
            cook: "მომზადება"
          },
          src: {
            buy: "ბაზარი",
            wb: "ზედნადები",
            cook: "ჩვენი ნ/ფ",
            syrve: "Syrve-ის თვითღირებულება"
          },
          unlinkedTitle: "Telegram-ის ხაზები, რომლებიც ვერ ვიცანი",
          unlinkedNote: "აირჩიეთ პროდუქტი — ეს სახელი დაიმახსოვრება და შემდეგში ბოტი თავად იცნობს.",
          noUnit: "ერთეული ვერ გადავიყვანე — წაშალეთ და ჩატში თავიდან დაწერეთ პროდუქტის ერთეულში.",
          del: "წაშლა",
          deleteOne: "წავშალო ეს ჩანაწერი? MyStorage-ში აღარ ჩაითვლება.",
          noBuys: "ამ პერიოდში ბაზრიდან შესყიდვა არ არის.",
          noBatches: "ამ პერიოდში არ მომზადებულა.",
          noRecipe: "Syrve-ში რეცეპტი არ აქვს — ინგრედიენტები არ აკლდება.",
          noPrice: "ფასი არ ვიცით",
          days: "დღე",
          exp: "ვადა",
          shelfHint: "ვარგისიანობა დღეებში — ერთხელ ჩაწერეთ, ყველა შემდეგ მომზადებაზე ვრცელდება შეცვლამდე.",
          pending: n => `Syrve-დან ${n} ინგრედიენტის თვითღირებულება იკითხება…`,
          costError: "Syrve-ის თვითღირებულება ვერ წავიკითხე: ",
          buysNote: "Telegram: „მივიღეთ:“ — თითო ხაზზე პროდუქტი, რაოდენობა და გადახდილი თანხა (მაგ. „პომიდორი 3 კგ 18₾“). ფასი = თანხა ÷ რაოდენობა.",
          cooksNote: "Telegram: „მოვამზადეთ:“ — თითო ხაზზე ნახევარფაბრიკატი და რაოდენობა. თვითღირებულება = რეცეპტი × ჩვენი ბოლო შესყიდვის ფასი (ბაზარი / ზედნადები), სადაც არ გვაქვს — Syrve-ის."
        },
        xl: {
          sheet: "ინვენტარიზაცია",
          name: "პროდუქტი",
          group: "ჯგუფი",
          unit: "ერთეული",
          counted: "ფაქტიური"
        },
        errors: {
          no_header: "ფაილში ვერ ვიპოვე სვეტი „ფაქტიური“.",
          xlsx: "Excel-ის ბიბლიოთეკა ვერ ჩაიტვირთა — შეამოწმეთ ინტერნეტი.",
          no_rows: "ფაილში დათვლილი რაოდენობა ვერ ვიპოვე (სვეტი „ფაქტიური“ ცარიელია ან პროდუქტები ვერ ვიცანი).",
          bad_day: "დათვლის თარიღი არასწორია.",
          before_start: "ეს თარიღი MyStorage-ის დაწყებამდეა.",
          not_latest: "მხოლოდ ბოლო ინვენტარიზაცია იშლება.",
          no_start: "ჯერ ატვირთეთ პირველი ინვენტარიზაცია (MyStorage → ⬆).",
          bad_number: "რიცხვი არასწორია.",
          syrve_missing: "ვერ შეინახა: Syrve-ს გაყიდვები ვერ ჩაიტვირთა, ამიტომ MyStorage-ის რიცხვი შეიძლება არასწორი იყოს. სცადეთ, როცა Syrve კვლავ უპასუხებს.",
          not_found: "ვერ მოიძებნა.",
          bad_file: "ფაილი ვერ შევინახე."
        }
      }
    },
    semi: {
      search: "ნახევარფაბრიკატის ძებნა…",
      kg: "კგ",
      semiTag: "ნ/ფ",
      total: "სულ",
      kpi: {
        items: "ნახევარფაბრიკატი",
        withRecipe: "რეცეპტით",
        pending: "ფასები იკითხება"
      },
      pendingNote: "Syrve-დან თვითღირებულებები ნაწილ-ნაწილ იკითხება",
      error: "Syrve-დან მონაცემი ვერ მივიღე: ",
      col: {
        name: "ნახევარფაბრიკატი",
        unit: "ერთ.",
        norm: "ნორმა",
        output: "სულ გამოსავალი",
        recipeCost: "რეცეპტის თვითღირებულება",
        perUnitRow: "1 ერთეულზე",
        perKgRow: "1 კგ-ზე",
        sku: "SKU",
        product: "პროდუქტი",
        gross: "ბრუტო (ერთ.)",
        grossKg: "ბრუტო, კგ",
        cold: "ცივი დამუშ. დანაკარგი",
        netKg: "ნეტო, კგ",
        heat: "თერმ. დამუშ. დანაკარგი",
        outKg: "გამოსავალი, კგ",
        cost: "თვითღირ., ₾",
        perUnit: "ფასი ერთეულზე",
        perKg: "ფასი 1 კგ-ზე"
      },
      norm: "ნორმა",
      output: "სულ გამოსავალი",
      writeoff: "ჩამოწერის მეთოდი",
      cost: "თვითღირებულება",
      validFrom: "რეცეპტი მოქმედებს",
      writeoffNames: {
        ingredients: "ინგრედიენტების ჩამოწერა",
        product: "თავად ნახევარფაბრიკატის ჩამოწერა"
      },
      subOf: (name, out, unit) => `${name} — რეცეპტი ${out} ${unit}-ზე`,
      noRecipe: "რეცეპტი არ აქვს",
      noRecipeLong: "Syrve-ში ამ ნახევარფაბრიკატს დღეს მოქმედი რეცეპტი არ აქვს.",
      empty: "ნახევარფაბრიკატი არ მოიძებნა",
      note: "Syrve-დან: ნახევარფაბრიკატები და მათი დღეს მოქმედი რეცეპტები, Syrve-ის თვითღირებულებით (როგორც მენიუში). დააჭირეთ — რეცეპტი; ▸ ინგრედიენტზე — მისი რეცეპტი."
    },
    report: {
      title: "საქონლის ხარჯი",
      presets: {
        today: "დღეს",
        yesterday: "გუშინ",
        week: "ეს კვირა",
        month: "ეს თვე",
        lastMonth: "წინა თვე"
      },
      from: "დან",
      to: "მდე",
      kpi: {
        cost: "ხარჯი, თვითღირებულება",
        items: "პროდუქტი",
        days: "დღე გაყიდვებით",
        perDay: "საშუალოდ დღეში"
      },
      search: "პროდუქტის ძებნა…",
      allGroups: "ყველა ჯგუფი",
      type: "ტიპი",
      kinds: {
        all: "ყველა ტიპი",
        goods: "ნედლეული",
        semi: "ნახევარფაბრიკატი (ნ/ფ)",
        other: "სხვა"
      },
      sortBy: "დალაგება",
      sorts: {
        most: "ყველაზე მეტი ხარჯი",
        least: "ყველაზე ნაკლები ხარჯი",
        costMost: "ყველაზე ძვირი ხარჯი",
        costLeast: "ყველაზე იაფი ხარჯი"
      },
      col: {
        name: "პროდუქტი",
        group: "ჯგუფი",
        unit: "ერთ.",
        qty: "ხარჯი",
        cost: "თვითღირებულება",
        avg: "საშუალოდ დღეში",
        share: "წილი"
      },
      semiTag: "ნ/ფ",
      totalRow: n => `სულ · ${n} პროდუქტი`,
      empty: "ამ პერიოდში ხარჯი არ არის",
      error: "Syrve-დან მონაცემი ვერ მივიღე: ",
      note: "Syrve-ის „საქონლის ხარჯი“ (Product COST): რამდენი წაიღო გაყიდვებმა რეცეპტით. საშუალო დღეში = ხარჯი ÷ დღეები გაყიდვებით. სვეტის სათაურზე დაჭერით — დიდიდან პატარისკენ / პატარიდან დიდისკენ. პროდუქტზე დაჭერით — შევსებები და კერძები.",
      det: {
        restocks: "შევსება (მომწოდებლის ზედნადები)",
        dishes: "სად დაიხარჯა (კერძები)",
        col: {
          day: "თარიღი",
          num: "ზედნადები №",
          supplier: "მომწოდებელი",
          qty: "რაოდენობა",
          price: "ფასი",
          sum: "თანხა",
          dish: "კერძი",
          used: "ხარჯი",
          cost: "თვითღირებულება",
          share: "წილი"
        },
        restockTotal: (n, q) => `სულ ${n} შევსება · ${q}`,
        usedTotal: "სულ",
        noRestocks: "ამ პერიოდში შევსება არ ყოფილა",
        noDishes: "ამ პერიოდში ხარჯი არ არის",
        error: "ვერ წავიკითხე: ",
        close: "დახურვა"
      }
    }
  },
  en: {
    appSub: "PriceCheck",
    navMain: "Main",
    navDashboard: "Dashboard",
    tabs: {
      products: "Products",
      semi: "Semi-finished",
      distributors: "Distributors",
      bazaar: "Bazaar",
      orders: "Orders",
      storage: "Storage",
      report: "Report",
      mistakes: "Mistakes",
      debts: "Debts",
      history: "History"
    },
    sync: {
      ok: "✓ Synced",
      saving: "Saving…",
      error: "⚠ Offline"
    },
    search: "Search…",
    searchProduct: "Search products…",
    allCats: "All categories",
    allSuppliers: "All suppliers",
    allTypes: "All types",
    all: "All",
    typeDistributor: "Distributor",
    typeBazaar: "Bazaar",
    add: "+ Add",
    csv: "↓ CSV",
    edit: "Edit",
    col: {
      n: "#",
      cat: "Cat.",
      name: "Name",
      code: "rs.ge code",
      supplier: "Supplier",
      contact: "Contact",
      size: "Size",
      netSize: "Net size",
      price: "Price ₾",
      unitPrice: "Unit price",
      comment: "Note"
    },
    kpi: {
      products: "Products",
      suppliers: "Suppliers",
      avgPrice: "Avg. price",
      alternatives: "Alternatives",
      priceKnown: "Price known",
      priceUnknown: "Price unknown",
      open: "Open mistakes",
      sentToDistributor: "Sent to supplier",
      resolved: "Resolved",
      openAmount: "Open amount",
      total: "Total records",
      approved: "Approved",
      sentToAccountant: "Sent to accountant",
      ordersReceived: "Orders received"
    },
    noProducts: "No products found",
    noProductsYet: "No products yet — add one with “+ Add”.",
    noSuppliers: "No suppliers yet",
    bazaarEmpty: "No bazaar suppliers yet — add one with “+ Add”.",
    alt: "Alt.",
    bazaarTag: "Bazaar",
    order: "Order",
    clear: "Clear",
    clearConfirm: "Clear the whole order?",
    orderEmpty: "No products added",
    orderHint: "Tap “+” to add a product, or let an employee write the list in the Telegram group.",
    positions: n => `${n} item${n === 1 ? "" : "s"}`,
    qty: "Qty",
    unit: "Unit",
    commentPh: "Note…",
    whatsappTo: s => `WhatsApp — ${s}`,
    noPhone: "No number saved — you will pick the contact in WhatsApp",
    received: "Received — move to History",
    receivedConfirm: s => `${s}: goods received? They will move to History.`,
    sentAt: d => `✓ Sent ${d}`,
    resend: "Changed — send again",
    estTotal: "Estimated total",
    fromTelegram: "Telegram",
    deleted: "deleted product",
    waybillNo: n => `Waybill № ${n}`,
    checkedBy: "Checked by",
    reason: "Reason",
    noReason: "No reason written yet",
    lines: n => `Lines (${n})`,
    sendDistributor: "Send to distributor",
    sendAccountant: "Send to accountant",
    sendAgain: "Send again",
    markResolved: "✓ Resolved",
    reopen: "↩ Reopen",
    resolveConfirm: "Mark as resolved? It will move to History.",
    mistakesEmpty: "No mistakes ",
    historyEmpty: "History is empty",
    status: {
      approved: "Approved",
      rejected: "Open",
      resolved: "Resolved mistake",
      received: "Order received"
    },
    allStatuses: "All statuses",
    orderReceivedTitle: s => `Order received — ${s}`,
    receivedFromOrder: "Received from order",
    distributorSent: d => `✓ Sent to supplier ${d}`,
    accountantSent: d => `✓ Sent to accountant ${d}`,
    lineStatus: {
      ok: "matches",
      high: "higher",
      low: "lower",
      unknown: "not in list",
      noprice: "no base price"
    },
    base: "base",
    debtsTitle: "Debts",
    debtsSoon: "This section is coming soon.",
    newProduct: "New product",
    editProduct: "Edit product",
    f: {
      type: "Type",
      category: "Category",
      name: "Name",
      nameRs: "Name on rs.ge",
      code: "rs.ge code",
      supplier: "Supplier",
      contactName: "Contact person",
      phone: "Phone (WhatsApp)",
      size: "Size",
      netSize: "Net size",
      price: "Price ₾",
      altSupplier: "Alt. supplier",
      comment: "Note"
    },
    nameRequired: "Name is required",
    delete: "Delete",
    deleteConfirm: n => `Delete “${n}”?`,
    cancel: "Cancel",
    save: "Save",
    saved: "✓ Saved",
    saveFailed: "Could not save. Please try again.",
    settings: "Settings",
    accountant: "Accountant",
    accountantPhone: "Accountant's WhatsApp number",
    accountantHint: "Approved waybills are sent to this number from History.",
    language: "Language",
    systemStatus: "System status",
    statusLabels: {
      storage: "Data storage",
      telegramBot: "Telegram bot",
      rsgeLogin: "rs.ge connection",
      gemini: "Photo reading (Gemini)",
      ceoRegistered: "CEO registered",
      passwordSet: "Password set"
    },
    botHelp: "Telegram bot commands",
    botHelpText: ["In the group: a waybill photo or number — price check", "In the group: a list, one product per line (e.g. “რუკოლა 2კგ”) — added to the order", "CEO's private chat: /password new_password — change the website password", "Any group: /chatid — the group's ID"],
    logout: "Log out",
    close: "Close",
    loginTitle: "Log in",
    roles: { ceo: "CEO", manager: "Manager" },
    whoLogsIn: "Who is logging in",
    pwTitle: "New password",
    pwWhy: "Before you continue, choose your own password of at least 12 characters. Only you should know it.",
    pwCurrent: "Current password",
    pwNew: "New password",
    pwAgain: "New password again",
    pwChange: "Change password",
    pwErr: { wrong: "The current password is wrong", too_short: "The password needs at least 12 characters", too_long: "The password is too long", same: "The new password must be different from the old one", mismatch: "The new passwords don't match", bad_name: "Write a name", manager_exists: "One manager is already switched on. Switch that one off first." },
    account: "Account",
    users: "Users",
    usersHint: "The manager logs in with their own password. You give the first one, and the manager changes it at the first login.",
    userName: "Name",
    firstPassword: "First password (at least 12 characters)",
    addManager: "Add manager",
    newPassword: "Give a new password",
    turnOff: "Switch off",
    turnOn: "Switch on",
    turnOffConfirm: n => `Switch off “${n}”? They are logged out everywhere at once.`,
    isOff: "Switched off",
    mustChange: "Has not changed the password yet",
    conflict: "Someone else changed this product in the meantime. Press again to keep your version, or close the window to see theirs.",
    password: "Password",
    login: "Log in",
    wrongPassword: "Wrong password",
    tooMany: "Too many attempts — try again in 15 minutes",
    notSet: "No password set yet. The CEO should send the bot (in a private chat): /password new_password",
    connError: "Connection error — please try again",
    loading: "Loading…",
    stock: {
      search: "Search products…",
      all: "All",
      low: "Running low",
      withMin: "With minimum",
      allStores: "All stores",
      onlyDiff: "Only differences",
      onlySame: "Only matching",
      prioNames: {
        red: "High priority",
        yellow: "Moderate priority",
        cyan: "Low priority"
      },
      refresh: "↻ Refresh",
      views: {
        compare: "Compare",
        syrve: "Syrve",
        my: "MyStorage"
      },
      col: {
        prio: "Priority",
        name: "Product",
        syrve: "Syrve",
        min: "Minimum",
        inv: "Reconciliation Δ",
        status: "Status",
        diff: "Difference",
        same: "Matches"
      },
      kpi: {
        products: "Products",
        low: "Running low",
        lastInv: "Last reconciliation",
        asOf: "Syrve updated",
        endOfDay: "Stock at end of day",
        match: "Syrve / MyStorage",
        since: d => `MyStorage since ${d}`
      },
      today: "Today",
      yesterday: "Yesterday",
      date: "Date",
      pastNote: "A past day: Syrve's stock at the end of that day (like Syrve Office's \"Stock balance\"). MyStorage, minimums and alarms are for today only.",
      noInv: "none in 2 months",
      invDoc: (n, c) => `${n ? "№ " + n + " · " : ""}${c} item(s) differed`,
      myHint: "MyStorage — our own warehouse count. Typing a new number is a hand edit, kept in History (when, before, after).",
      diffHint: "MyStorage − Syrve (all stores together).",
      sameHint: "✓ — MyStorage and Syrve are equal; ✗ — they differ.",
      sameYes: "matches",
      sameNo: "differs",
      notStarted: "MyStorage hasn't started yet — it starts with the first Excel stocktake.",
      minHint: "When MyStorage (Syrve, for an item MyStorage doesn't count yet) falls to the minimum, the bot posts an alarm in the Telegram group.",
      alarm: {
        open: "Sent",
        approved: "Ordered",
        rejected: "Not ordered",
        low: "Running low"
      },
      linked: "Orders as:",
      autoLinked: "auto",
      noLink: "Not linked to PriceCheck",
      autoOpt: "— automatic —",
      unlinkOpt: "— don't link —",
      changeLink: "change",
      noGroup: "The Telegram group is not set. Send /chatid in the staff group and put the number into the settings as GROUP_CHAT_ID.",
      invError: "Could not read reconciliations: ",
      error: "Could not get data from Syrve: ",
      showing: (a, b) => `Showing ${a} of ${b} — narrow the search`,
      empty: "No products found",
      my: {
        open: "Movements",
        kpi: {
          start: "MyStorage started",
          startNote: "with the first stocktake",
          notStarted: "not started yet",
          counted: "Counted",
          lastTake: "Last stocktake",
          unlinked: "Unlinked waybill lines"
        },
        show: "show",
        startTitle: "To start MyStorage:",
        startSteps: ["„Excel“ — download the sheet (every product, with Syrve's amount).", "When counting, fill in the „ფაქტიური“ (counted) column (empty = not counted).", "„⬆ Upload stocktake“ — pick the file (our ⬇ Excel or Syrve's stocktake form), the count date and „before opening“ / „after closing“."],
        syrveError: "Could not read Syrve sales / write-offs: ",
        incomplete: "Stock is incomplete: sales are not subtracted yet, so corrections and stocktake uploads are paused.",
        incompleteTag: "incomplete",
        export: "Excel",
        import: "Upload stocktake",
        history: "History",
        onlyCounted: "Counted only",
        onlyNot: "Not counted yet",
        parts: {
          base: "Stocktake",
          in: "+ Waybills",
          buy: "+ Bazaar",
          cook: "± Cooking",
          sale: "− Sales",
          wo: "− Write-offs",
          edit: "± By hand"
        },
        subs: {
          stock: "Stock",
          buys: "Bazaar",
          cooks: "Cooked"
        },
        unlinkedTg: n => `${n} Telegram line(s) not recognised — link them in „Bazaar“ / „Cooked“.`,
        col: {
          lastIn: "Last arrival",
          date: "Date",
          move: "Movement",
          detail: "Detail",
          change: "Change",
          after: "Balance",
          product: "Product",
          counted: "Counted",
          diff: "Difference",
          file: "File",
          rows: "Lines",
          take: "Stocktake",
          other: "Was",
          confirmed: "Confirmed",
          was: "Before",
          now: "After",
          waybill: "Waybill",
          seller: "Supplier",
          rsName: "rs.ge name",
          qty: "Qty",
          exp: "Expires"
        },
        kinds: {
          start: "Stocktake",
          in: "Waybill",
          buy: "Bazaar",
          cook: "Cooked",
          used: "Cooking",
          sale: "Sales",
          wo: "Write-off",
          edit: "By hand"
        },
        moveNote: {
          start: "Opening amount (counted)",
          sale: "Syrve: the day's sales by recipe",
          wo: "Syrve: write-off acts",
          semiSale: "the day's sales — the semi-finished good itself (instead of Syrve's ingredients)"
        },
        usedFor: n => `to cook ${n}`,
        how: {
          size: "by size",
          learned: "from Syrve",
          pc: "1:1",
          unit: ""
        },
        warn: n => `⚠ ${n} waybill line(s) could not be converted to the unit and don't count — fill in „ზომა (ნეტო)“ in Products.`,
        warnLine: "Could not convert to the unit — fill in „ზომა (ნეტო)“ in Products",
        period: "Period:",
        noMoves: "No movements in this period.",
        notStartedItem: "MyStorage hasn't started — movements show after the first stocktake.",
        fromTake: d => `stocktake ${d}`,
        prods: "PriceCheck products whose approved waybills are added here:",
        noProds: "No product linked — no waybills are added.",
        add: "+ product",
        remove: "Remove",
        noCode: "no code",
        missSyrve: "Difference from Syrve",
        missMy: "Difference from MyStorage",
        takeOf: (d, m) => `stocktake ${d} (${m})`,
        modes: {
          open: "before opening",
          close: "after closing"
        },
        confirm: "Confirm",
        confirmAll: "Confirm all",
        fix: "= counted",
        fixHint: "Corrects MyStorage by hand to the counted amount (kept in History) and confirms the line.",
        unlinkedTitle: "Approved waybill lines that aren't added to any product",
        unlinkedNote: "Link them: ▸ on a storage product → „+ product“ (the PriceCheck product needs the right code and supplier).",
        hist: {
          takes: "Stocktakes",
          noTakes: "None uploaded yet",
          archived: "Confirmed differences",
          noArchived: "Nothing yet",
          edits: "Hand edits",
          noEdits: "Nothing yet"
        },
        startTag: "start",
        importedAt: "uploaded",
        del: "Delete",
        missRows: n => `${n} line(s) not recognised`,
        deleteFirst: "This is the first stocktake — deleting it restarts MyStorage (hand edits are deleted too). Delete?",
        deleteOne: d => `Delete the stocktake of ${d}?`,
        importTitle: "Upload a stocktake",
        importFirst: "First stocktake: the counted amounts become MyStorage's opening amounts. In our ⬇ Excel an empty „ფაქტიური“ = the product isn't counted yet; in Syrve's stocktake form an empty count = 0.",
        importLater: "MyStorage won't change — you'll see the differences from Syrve and from MyStorage separately; „Confirm“ moves them to History.",
        file: "Excel file",
        countDay: "Count date",
        readRows: (a, b) => `${a} line(s) read, ${b} counted`,
        formNote: n => `Syrve's stocktake form (${n} sheet(s)) — an empty „ფაქტიური ნაშთი“ = 0.`,
        dateFromFile: "Date taken from the file — change it if needed.",
        fileKept: "The file is kept with the stocktake.",
        download: "Download",
        cancel: "Cancel",
        doImport: "Upload",
        note: "MyStorage = stocktake + waybills approved in Telegram + bazaar („მივიღეთ:“) ± cooked semi-finished goods („მოვამზადეთ:“ — added, their ingredients taken) − Syrve sales (by recipe; a semi-finished good we track is taken itself) − Syrve write-off acts ± hand edits.",
        tg: {
          periods: {
            week: "Week",
            month: "Month",
            year: "Year"
          },
          prevNote: "compared with the previous period of the same length",
          kpi: {
            buys: "Purchases",
            spent: "Spent",
            vsPrev: "vs previous:",
            products: "Products",
            batches: "Batches",
            cookCost: "Cost",
            semis: "Semi-finished cooked"
          },
          col: {
            bought: "Bought",
            spent: "Paid",
            avg: "Avg. price",
            prev: "Previous period",
            change: "Change",
            by: "Who",
            written: "Written in chat",
            unitPrice: "Unit price",
            kind: "Type",
            link: "Which product",
            cooked: "Cooked",
            costUnit: "Cost per unit",
            shelf: "Shelf life",
            lastBatch: "Last batch",
            ingredient: "Ingredient",
            used: "Used",
            cost: "Cost",
            priceFrom: "Price from"
          },
          kinds: {
            buy: "Bazaar",
            cook: "Cooked"
          },
          src: {
            buy: "bazaar",
            wb: "waybill",
            cook: "our semi-finished",
            syrve: "Syrve cost price"
          },
          unlinkedTitle: "Telegram lines that weren't recognised",
          unlinkedNote: "Pick the product — the name is remembered and the bot recognises it next time.",
          noUnit: "Could not convert the unit — delete it and write it again in the product's unit.",
          del: "Delete",
          deleteOne: "Delete this entry? It no longer counts in MyStorage.",
          noBuys: "No bazaar purchases in this period.",
          noBatches: "Not cooked in this period.",
          noRecipe: "No recipe in Syrve — no ingredients are taken.",
          noPrice: "no price known",
          days: "days",
          exp: "expires",
          shelfHint: "Shelf life in days — type it once, it applies to every following batch until changed.",
          pending: n => `Reading ${n} ingredient cost price(s) from Syrve…`,
          costError: "Could not read Syrve cost prices: ",
          buysNote: "Telegram: „მივიღეთ:“ — one product per line with amount and the price paid (e.g. „პომიდორი 3 კგ 18₾“). Price = paid ÷ amount.",
          cooksNote: "Telegram: „მოვამზადეთ:“ — one semi-finished good per line with the amount. Cost = recipe × our latest purchase price (bazaar / waybill), Syrve's where we have none."
        },
        xl: {
          sheet: "Stocktake",
          name: "პროდუქტი",
          group: "ჯგუფი",
          unit: "ერთეული",
          counted: "ფაქტიური"
        },
        errors: {
          no_header: "Could not find the „ფაქტიური“ (counted) column.",
          xlsx: "The Excel library could not load — check the internet connection.",
          no_rows: "No counted amounts in the file (the „ფაქტიური“ column is empty or the products weren't recognised).",
          bad_day: "Wrong count date.",
          before_start: "This date is before MyStorage started.",
          not_latest: "Only the newest stocktake can be deleted.",
          no_start: "Upload the first stocktake first (MyStorage → ⬆).",
          bad_number: "Not a number.",
          syrve_missing: "Not saved: Syrve's sales didn't load, so the MyStorage number may be wrong. Try again when Syrve answers.",
          not_found: "Not found.",
          bad_file: "The file could not be saved."
        }
      }
    },
    semi: {
      search: "Search semi-finished…",
      kg: "kg",
      semiTag: "semi",
      total: "Total",
      kpi: {
        items: "Semi-finished goods",
        withRecipe: "With a recipe",
        pending: "Prices being read"
      },
      pendingNote: "Syrve cost prices are read a batch at a time",
      error: "Could not get data from Syrve: ",
      col: {
        name: "Semi-finished good",
        unit: "Unit",
        norm: "Usage norm",
        output: "Total output",
        recipeCost: "Recipe cost",
        perUnitRow: "Per unit",
        perKgRow: "Per kg",
        sku: "SKU",
        product: "Product",
        gross: "Gross (unit)",
        grossKg: "Gross, kg",
        cold: "Cold loss",
        netKg: "Net, kg",
        heat: "Heat loss",
        outKg: "Output, kg",
        cost: "Cost, ₾",
        perUnit: "Price per unit",
        perKg: "Price per kg"
      },
      norm: "Usage norm",
      output: "Total output",
      writeoff: "Write-off method",
      cost: "Cost",
      validFrom: "Recipe valid from",
      writeoffNames: {
        ingredients: "Write off ingredients",
        product: "Write off the semi-finished good"
      },
      subOf: (name, out, unit) => `${name} — recipe for ${out} ${unit}`,
      noRecipe: "no recipe",
      noRecipeLong: "This semi-finished good has no recipe valid today in Syrve.",
      empty: "No semi-finished goods found",
      note: "From Syrve: semi-finished goods and their recipes valid today, at Syrve's cost prices (as in the Menu). Click a row for its recipe; ▸ on an ingredient opens its own recipe."
    },
    report: {
      title: "Stock usage",
      presets: {
        today: "Today",
        yesterday: "Yesterday",
        week: "This week",
        month: "This month",
        lastMonth: "Last month"
      },
      from: "from",
      to: "to",
      kpi: {
        cost: "Usage, at cost",
        items: "Products",
        days: "Days with sales",
        perDay: "Average per day"
      },
      search: "Search products…",
      allGroups: "All groups",
      type: "Type",
      kinds: {
        all: "All types",
        goods: "Raw goods",
        semi: "Semi-finished",
        other: "Other"
      },
      sortBy: "Sort",
      sorts: {
        most: "Most used first",
        least: "Least used first",
        costMost: "Highest cost first",
        costLeast: "Lowest cost first"
      },
      col: {
        name: "Product",
        group: "Group",
        unit: "Unit",
        qty: "Used",
        cost: "Cost",
        avg: "Avg per day",
        share: "Share"
      },
      semiTag: "semi",
      totalRow: n => `Total · ${n} products`,
      empty: "No usage in this period",
      error: "Could not get data from Syrve: ",
      note: "Syrve's „Product COST“: what sales took out by recipe. Average per day = usage ÷ days with sales. Click a column header to sort highest first / lowest first. Click a product to see its restocks and dishes.",
      det: {
        restocks: "Restocks (supplier waybills)",
        dishes: "Where it was used (dishes)",
        col: {
          day: "Date",
          num: "Waybill №",
          supplier: "Supplier",
          qty: "Quantity",
          price: "Price",
          sum: "Sum",
          dish: "Dish",
          used: "Used",
          cost: "Cost",
          share: "Share"
        },
        restockTotal: (n, q) => `Total ${n} restock(s) · ${q}`,
        usedTotal: "Total",
        noRestocks: "No restocks in this period",
        noDishes: "No usage in this period",
        error: "Could not read: ",
        close: "Close"
      }
    }
  }
};
const TABS = ["products", "semi", "distributors", "bazaar", "orders", "storage", "report", "mistakes", "debts", "history"];
const CATEGORIES = ["ხორცეული", "ყველი", "ზეთი", "პასტა", "ბოსტნეული", "რძის პროდუქტი", "ყავა", "თხილეული", "გაყინული", "სხვა"];
const CAT_EN = {
  "ხორცეული": "Meat",
  "ყველი": "Cheese",
  "ზეთი": "Oil",
  "პასტა": "Pasta",
  "ბოსტნეული": "Vegetables",
  "რძის პროდუქტი": "Dairy",
  "ყავა": "Coffee",
  "თხილეული": "Nuts",
  "გაყინული": "Frozen",
  "სხვა": "Other"
};
const CAT_COLORS = {
  "ხორცეული": ["#e3bfa9", "#6b2b17"],
  "ყველი": ["#ecd9a4", "#62480b"],
  "ზეთი": ["#d5d5a0", "#474b12"],
  "პასტა": ["#ebcaa6", "#6b3a14"],
  "ბოსტნეული": ["#cdd3ae", "#3c4a1d"],
  "რძის პროდუქტი": ["#e6dcc9", "#54402f"],
  "ყავა": ["#d8bfa5", "#4d2b16"],
  "თხილეული": ["#dfc7a8", "#5c3a1a"],
  "გაყინული": ["#d3d2c6", "#3d4540"],
  "სხვა": ["#ded2be", "#55453a"]
};
function catColor(cat) {
  if (CAT_COLORS[cat]) return CAT_COLORS[cat];
  let h = 0;
  for (const ch of String(cat)) h = (h * 31 + ch.codePointAt(0)) % 360;
  return [`hsl(${20 + h % 60} 38% 80%)`, `hsl(${20 + h % 60} 45% 20%)`];
}
const num = v => Number(v) || 0;
const money = n => num(n) > 0 ? `${num(n).toFixed(2)}₾` : "—";
const NET_UNITS = ["კგ", "ლ", "ც"];
const unitPrice = p => {
  const m = String(p.unit || "").replace(",", ".").match(/(\d+(?:\.\d+)?)\s*([^\d\s.,x×]*)/);
  const size = m ? Number(m[1]) : 0;
  return size > 0 && num(p.basePrice) > 0 ? `${(num(p.basePrice) / size).toFixed(2)}₾${m[2] ? "/" + m[2] : ""}` : "";
};
const qtyStr = n => String(Math.round(num(n) * 1000) / 1000);
const norm = s => String(s ?? "").toLowerCase().trim();
function fmtDate(iso, withYear = false) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d)) return String(iso).slice(0, 10);
  const p = x => String(x).padStart(2, "0");
  return `${p(d.getDate())}.${p(d.getMonth() + 1)}${withYear ? "." + d.getFullYear() : ""} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
function waNumber(phone) {
  let d = String(phone ?? "").replace(/\D/g, "");
  if (d.startsWith("00")) d = d.slice(2);
  if (d.length === 9) d = "995" + d;
  if (d.length === 10 && d.startsWith("0")) d = "995" + d.slice(1);
  return d.length >= 10 && d.length <= 15 ? d : "";
}
const waUrl = (phone, text) => `https://wa.me/${waNumber(phone)}${text ? "?text=" + encodeURIComponent(text) : ""}`;
function downloadCsv(filename, header, rows) {
  const esc = v => {
    const s = String(v ?? "");
    return /[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = "﻿" + [header, ...rows].map(r => r.map(esc).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], {
    type: "text/csv;charset=utf-8"
  }));
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    URL.revokeObjectURL(a.href);
    a.remove();
  }, 500);
}
class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}
const PAGE_ID = Date.now().toString(36) + Math.random().toString(36).slice(2); // two quick saves from this page are not a conflict
async function api(path, body, method) {
  const res = await fetch(path, {
    method: method || (body !== undefined ? "POST" : "GET"),
    headers: body !== undefined ? {
      "Content-Type": "application/json"
    } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    credentials: "same-origin"
  });
  let data = null;
  try {
    data = JSON.parse(await res.text());
  } catch {}
  if (!res.ok) throw new ApiError(data?.error || `HTTP ${res.status}`, res.status);
  return data;
}
function readLang() {
  try {
    return localStorage.getItem("pc_lang") === "en" ? "en" : "ka";
  } catch {
    return "ka";
  }
}
function tabFromHash() {
  const h = (location.hash || "").replace("#", "");
  return TABS.includes(h) ? h : "products";
}
function WaIcon({
  size = 14
}) {
  return React.createElement("svg", {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "currentColor",
    "aria-hidden": "true"
  }, React.createElement("path", {
    d: "M12.04 2C6.58 2 2.13 6.45 2.13 11.91c0 1.75.46 3.45 1.32 4.95L2.05 22l5.25-1.38c1.45.79 3.08 1.21 4.74 1.21 5.46 0 9.91-4.45 9.91-9.91C21.95 6.45 17.5 2 12.04 2zm5.79 14.06c-.24.68-1.42 1.3-1.95 1.34-.5.05-.97.23-3.27-.68-2.77-1.09-4.52-3.92-4.66-4.1-.13-.18-1.11-1.48-1.11-2.82 0-1.34.7-2 .95-2.27.25-.27.54-.34.72-.34h.52c.17 0 .39-.06.61.47.24.56.79 1.92.86 2.06.07.14.11.3.02.48-.09.18-.14.3-.27.46-.13.16-.28.36-.4.48-.13.13-.27.28-.12.55.16.27.7 1.15 1.5 1.86 1.03.92 1.9 1.2 2.17 1.34.27.13.43.11.59-.07.16-.18.68-.79.86-1.06.18-.27.36-.23.61-.14.25.09 1.59.75 1.86.89.27.13.45.2.52.32.07.11.07.66-.17 1.34z"
  }));
}
function CatPill({
  cat,
  lang
}) {
  if (!cat) return React.createElement("span", {
    className: "muted"
  }, "—");
  const [bg, fg] = catColor(cat);
  return React.createElement("span", {
    className: "pill",
    style: {
      background: bg,
      color: fg
    }
  }, lang === "en" && CAT_EN[cat] ? CAT_EN[cat] : cat);
}
function Kpis({
  items
}) {
  return React.createElement("div", {
    className: "kpis"
  }, items.map(([label, value], i) => React.createElement("div", {
    className: "card kpi",
    key: i
  }, React.createElement("div", {
    className: "kpi-label"
  }, label), React.createElement("div", {
    className: "kpi-value"
  }, value))));
}
function Contact({
  name,
  phone
}) {
  if (!name && !phone) return React.createElement("span", {
    className: "muted"
  }, "—");
  const n = waNumber(phone);
  return React.createElement("span", {
    className: "contact"
  }, name ? name + " " : "", phone, n && React.createElement("a", {
    className: "dot",
    href: waUrl(phone),
    target: "_blank",
    rel: "noopener",
    title: "WhatsApp"
  }));
}
function Empty({
  children
}) {
  return React.createElement("div", {
    className: "empty"
  }, children);
}
const pwError = (t, code) => t.pwErr[code] || (code === "too_many" ? t.tooMany : t.connError);
function PasswordInput({ label, value, onChange, auto, focus }) {
  return React.createElement("label", { className: "field" }, React.createElement("span", { className: "field-label" }, label), React.createElement("input", {
    className: "input", type: "password", value, autoComplete: auto, autoFocus: !!focus, required: true, onChange: e => onChange(e.target.value)
  }));
}
function HiddenName({ role }) {
  return React.createElement("input", { type: "text", name: "username", autoComplete: "username", className: "hidden-name", tabIndex: -1, "aria-hidden": true, readOnly: true, value: role });
}
function ChangePassword({ t, role, onDone, onCancel }) {
  const [v, setV] = useState({ current: "", next: "", again: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = k => x => setV(o => ({ ...o, [k]: x }));
  const submit = async e => {
    e.preventDefault();
    if (v.next !== v.again) return setErr(t.pwErr.mismatch);
    setBusy(true);
    setErr("");
    try {
      await api("/api/password", { current: v.current, new: v.next });
      onDone();
    } catch (er) {
      setErr(pwError(t, er.message));
      setBusy(false);
    }
  };
  return React.createElement("form", { className: "pw-form", onSubmit: submit }, React.createElement(HiddenName, { role }),
    React.createElement(PasswordInput, { label: t.pwCurrent, value: v.current, onChange: set("current"), auto: "current-password", focus: true }),
    React.createElement(PasswordInput, { label: t.pwNew, value: v.next, onChange: set("next"), auto: "new-password" }),
    React.createElement(PasswordInput, { label: t.pwAgain, value: v.again, onChange: set("again"), auto: "new-password" }),
    err && React.createElement("div", { className: "error-text", role: "alert" }, err),
    React.createElement("div", { className: "row" }, React.createElement("button", { className: "btn-dark", disabled: busy }, busy ? "…" : t.save),
      React.createElement("button", { type: "button", className: "btn-outline", onClick: onCancel }, onCancel.label)));
}
function UsersSection({ t }) {
  const [users, setUsers] = useState(null);
  const [form, setForm] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api("/api/users").then(r => setUsers(r.users)).catch(() => setErr(t.connError));
  }, []);
  const send = async (path, body) => {
    setErr("");
    try {
      setUsers((await api(path, body)).users);
      setForm(null);
    } catch (er) {
      setErr(pwError(t, er.message));
    }
  };
  const managers = (users || []).filter(u => u.role === "manager");
  const active = managers.some(u => u.active);
  const submit = e => {
    e.preventDefault();
    if (form.id) send("/api/users/" + form.id, { password: form.password });else send("/api/users", { name: form.name, password: form.password });
  };
  return React.createElement(React.Fragment, null, React.createElement("div", { className: "section-title", "data-assist": "pricecheck.settings.users" }, t.users),
    React.createElement("div", { className: "small muted hint" }, t.usersHint),
    managers.map(u => React.createElement("div", { key: u.id, className: "user-row" },
      React.createElement("div", { className: "grow" }, React.createElement("div", null, u.name), React.createElement("div", { className: "small muted" }, t.roles[u.role], !u.active ? " · " + t.isOff : u.mustChange ? " · " + t.mustChange : "")),
      u.active && React.createElement("button", { className: "btn-outline", onClick: () => { setErr(""); setForm({ id: u.id, password: "" }); } }, t.newPassword),
      u.active ? React.createElement("button", { className: "btn-danger-outline", onClick: () => confirm(t.turnOffConfirm(u.name)) && send("/api/users/" + u.id, { active: false }) }, t.turnOff)
        : !active && React.createElement("button", { className: "btn-outline", onClick: () => send("/api/users/" + u.id, { active: true }) }, t.turnOn))),
    users && !active && !form && React.createElement("button", { className: "btn-outline", style: { marginTop: 10 }, onClick: () => { setErr(""); setForm({ name: "", password: "" }); } }, t.addManager),
    form && React.createElement("form", { className: "pw-form", onSubmit: submit },
      !form.id && React.createElement("label", { className: "field" }, React.createElement("span", { className: "field-label" }, t.userName), React.createElement("input", { className: "input", autoFocus: true, autoComplete: "off", required: true, maxLength: 80, value: form.name, onChange: e => setForm({ ...form, name: e.target.value }) })),
      React.createElement(PasswordInput, { label: t.firstPassword, value: form.password, onChange: x => setForm({ ...form, password: x }), auto: "new-password", focus: !!form.id }),
      React.createElement("div", { className: "row" }, React.createElement("button", { className: "btn-dark" }, t.save), React.createElement("button", { type: "button", className: "btn-outline", onClick: () => { setForm(null); setErr(""); } }, t.cancel))),
    err && React.createElement("div", { className: "error-text", role: "alert" }, err));
}
function AccountSection({ t, user }) {
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  const cancel = Object.assign(() => setOpen(false), { label: t.cancel });
  return React.createElement(React.Fragment, null, React.createElement("div", { className: "section-title" }, t.account),
    React.createElement("div", { className: "user-row" }, React.createElement("div", { className: "grow" }, React.createElement("div", null, user.name), user.name !== t.roles[user.role] && React.createElement("div", { className: "small muted" }, t.roles[user.role])),
      !open && React.createElement("button", { className: "btn-outline", "data-assist": "pricecheck.settings.password", onClick: () => { setSaved(false); setOpen(true); } }, t.pwChange)),
    saved && React.createElement("div", { className: "ok-text" }, t.saved),
    open && React.createElement(ChangePassword, { t, role: user.role, onDone: () => { setOpen(false); setSaved(true); }, onCancel: cancel }),
    user.role === "ceo" && React.createElement(UsersSection, { t }));
}
function Login({
  t,
  lang,
  setLang,
  passwordSet,
  onDone
}) {
  const [pw, setPw] = useState("");
  const [role, setRole] = useState(() => {
    try {
      return localStorage.getItem("login_role") === "manager" ? "manager" : "ceo";
    } catch {
      return "ceo";
    }
  });
  const pick = r => {
    setRole(r);
    setErr("");
    try {
      localStorage.setItem("login_role", r);
    } catch {}
  };
  const [err, setErr] = useState(passwordSet ? "" : t.notSet);
  const [busy, setBusy] = useState(false);
  const submit = async e => {
    e.preventDefault();
    if (!pw) return;
    setBusy(true);
    setErr("");
    try {
      await api("/api/login", {
        role,
        password: pw
      });
      onDone();
    } catch (er) {
      setErr(er.message === "wrong" ? t.wrongPassword : er.message === "too_many" ? t.tooMany : er.message === "not_set" ? t.notSet : t.connError);
    } finally {
      setBusy(false);
    }
  };
  return React.createElement("div", {
    className: "login-wrap"
  }, React.createElement("form", {
    className: "card login",
    onSubmit: submit
  }, React.createElement("div", {
    className: "login-top"
  }, React.createElement("div", {
    className: "brand"
  }, "Focacceria ", React.createElement("span", {
    className: "muted"
  }, "— ", t.appSub)), React.createElement("button", {
    type: "button",
    className: "btn-ghost small",
    onClick: () => setLang(lang === "ka" ? "en" : "ka")
  }, lang === "ka" ? "EN" : "ქა")), React.createElement("div", { className: "segmented roles", role: "group", "aria-label": t.whoLogsIn }, ["ceo", "manager"].map(r => React.createElement("button", {
    key: r,
    type: "button",
    className: role === r ? "on" : "",
    "aria-pressed": role === r,
    onClick: () => pick(r)
  }, t.roles[r]))), React.createElement(HiddenName, { role }), React.createElement("label", {
    className: "field-label"
  }, t.password), React.createElement("input", {
    className: "input",
    type: "password",
    autoFocus: true,
    value: pw,
    onChange: e => setPw(e.target.value),
    autoComplete: "current-password"
  }), err && React.createElement("div", {
    className: "error-text"
  }, err), React.createElement("button", {
    className: "btn-dark wide",
    disabled: busy || !pw
  }, busy ? "…" : t.login)));
}
function ProductTable({
  t,
  lang,
  rows,
  onEdit,
  emptyText
}) {
  return React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", {
    className: "c-n"
  }, t.col.n), React.createElement("th", null, t.col.cat), React.createElement("th", null, t.col.name), React.createElement("th", null, t.col.code), React.createElement("th", null, t.col.supplier), React.createElement("th", null, t.col.contact), React.createElement("th", null, t.col.size), React.createElement("th", null, t.col.netSize), React.createElement("th", null, t.col.price), React.createElement("th", null, t.col.unitPrice), React.createElement("th", null, t.col.comment), React.createElement("th", null))), React.createElement("tbody", null, rows.map((p, i) => React.createElement("tr", {
    key: p.id
  }, React.createElement("td", {
    className: "c-n muted"
  }, i + 1), React.createElement("td", null, React.createElement(CatPill, {
    cat: p.category,
    lang: lang
  })), React.createElement("td", {
    className: "strong"
  }, p.name, p.type === "bazaar" && React.createElement("span", {
    className: "tag"
  }, t.bazaarTag), p.isAlt && React.createElement("span", {
    className: "tag"
  }, "ALT")), React.createElement("td", {
    className: "muted mono"
  }, p.code || "—"), React.createElement("td", null, p.supplier || React.createElement("span", {
    className: "muted"
  }, "—")), React.createElement("td", null, React.createElement(Contact, {
    name: p.contactName,
    phone: p.phone
  })), React.createElement("td", null, p.unit || React.createElement("span", {
    className: "muted"
  }, "—")), React.createElement("td", null, p.netSize > 0 ? `${p.netSize} ${p.netUnit || NET_UNITS[0]}` : React.createElement("span", {
    className: "muted"
  }, "—")), React.createElement("td", {
    className: "strong"
  }, money(p.basePrice)), React.createElement("td", null, unitPrice(p) || React.createElement("span", {
    className: "muted"
  }, "—")), React.createElement("td", {
    className: "muted small"
  }, p.comment, p.altSupplier && React.createElement("div", null, t.alt, " ", p.altSupplier)), React.createElement("td", {
    className: "c-act"
  }, React.createElement("button", {
    className: "icon-btn",
    title: t.edit,
    onClick: () => onEdit(p)
  }, "✎"))))))), !rows.length && React.createElement(Empty, null, emptyText));
}
function productCsv(list, name) {
  downloadCsv(name, ["type", "category", "name", "nameRs", "code", "supplier", "contactName", "phone", "size", "price", "altSupplier", "comment", "netSize", "unitPrice"], list.map(p => [p.type, p.category, p.name, p.nameRs, p.code, p.supplier, p.contactName, p.phone, p.unit, p.basePrice, p.altSupplier, p.comment, p.netSize > 0 ? `${p.netSize} ${p.netUnit || NET_UNITS[0]}` : "", unitPrice(p)]));
}
function matchesSearch(p, q) {
  if (!q) return true;
  return [p.name, p.nameRs, p.code, p.supplier, p.contactName, p.phone, p.category, p.comment].some(v => norm(v).includes(q));
}
function ProductsTab({
  t,
  lang,
  products,
  onEdit,
  onAdd
}) {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [sup, setSup] = useState("");
  const [type, setType] = useState("");
  const cats = useMemo(() => [...new Set(products.map(p => p.category).filter(Boolean))].sort(), [products]);
  const sups = useMemo(() => [...new Set(products.map(p => p.supplier).filter(Boolean))].sort(), [products]);
  const rows = products.filter(p => matchesSearch(p, norm(q)) && (!cat || p.category === cat) && (!sup || p.supplier === sup) && (!type || p.type === type));
  const priced = products.filter(p => num(p.basePrice) > 0);
  const avg = priced.length ? priced.reduce((s, p) => s + num(p.basePrice), 0) / priced.length : 0;
  return React.createElement(React.Fragment, null, React.createElement(Kpis, {
    items: [[t.kpi.products, products.length], [t.kpi.suppliers, sups.length], [t.kpi.avgPrice, avg ? `${avg.toFixed(2)}₾` : "—"], [t.kpi.alternatives, products.filter(p => p.altSupplier || p.isAlt).length]]
  }), React.createElement("div", {
    className: "toolbar"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.search,
    value: q,
    onChange: e => setQ(e.target.value)
  }), React.createElement("select", {
    className: "input",
    value: cat,
    onChange: e => setCat(e.target.value)
  }, React.createElement("option", {
    value: ""
  }, t.allCats), cats.map(c => React.createElement("option", {
    key: c,
    value: c
  }, lang === "en" && CAT_EN[c] ? CAT_EN[c] : c))), React.createElement("select", {
    className: "input",
    value: sup,
    onChange: e => setSup(e.target.value)
  }, React.createElement("option", {
    value: ""
  }, t.allSuppliers), sups.map(s => React.createElement("option", {
    key: s,
    value: s
  }, s))), React.createElement("select", {
    className: "input",
    value: type,
    onChange: e => setType(e.target.value)
  }, React.createElement("option", {
    value: ""
  }, t.allTypes), React.createElement("option", {
    value: "distributor"
  }, t.typeDistributor), React.createElement("option", {
    value: "bazaar"
  }, t.typeBazaar)), React.createElement("button", {
    className: "btn-dark",
    "data-assist": "pricecheck.products.add",
    onClick: () => onAdd("distributor")
  }, t.add), React.createElement("button", {
    className: "btn-outline",
    "data-assist": "pricecheck.products.csv",
    onClick: () => productCsv(rows, "products.csv")
  }, t.csv)), React.createElement(ProductTable, {
    t: t,
    lang: lang,
    rows: rows,
    onEdit: onEdit,
    emptyText: products.length ? t.noProducts : t.noProductsYet
  }));
}
function groupBySupplier(products) {
  const map = new Map();
  for (const p of products) {
    const key = p.supplier || "";
    if (!key) continue;
    if (!map.has(key)) map.set(key, {
      name: key,
      products: [],
      contactName: "",
      phone: ""
    });
    const g = map.get(key);
    g.products.push(p);
    if (!g.phone && p.phone) {
      g.phone = p.phone;
      g.contactName = p.contactName;
    }
    if (!g.contactName && p.contactName) g.contactName = p.contactName;
  }
  return [...map.values()].sort((a, b) => b.products.length - a.products.length || a.name.localeCompare(b.name));
}
function SupplierCards({
  groups,
  onEdit,
  t
}) {
  return React.createElement("div", { className: "supplier-grid" }, groups.map(g => React.createElement("div", { className: "card supplier", key: g.name },
    React.createElement("div", { className: "supplier-who" }, React.createElement("div", { className: "strong" }, g.name),
      (g.contactName || g.phone) && React.createElement("div", { className: "supplier-contact" }, [g.contactName, g.phone].filter(Boolean).join(" "))),
    React.createElement("div", { className: "supplier-products" }, g.products.map(p => React.createElement("button", { key: p.id, className: "pick", title: t.edit, onClick: () => onEdit(p) }, p.name))),
    waNumber(g.phone) && React.createElement("a", { className: "btn-wa", href: waUrl(g.phone), target: "_blank", rel: "noopener" }, React.createElement(WaIcon, { size: 16 }), " WhatsApp"))));
}
function DistributorsTab({
  t,
  products,
  onEdit
}) {
  const groups = groupBySupplier(products.filter(p => p.type !== "bazaar"));
  return React.createElement(React.Fragment, null, React.createElement(Kpis, {
    items: [[t.kpi.suppliers, groups.length], ...groups.slice(0, 3).map(g => [g.name, g.products.length])]
  }), groups.length ? React.createElement(SupplierCards, {
    groups: groups,
    onEdit: onEdit,
    t: t
  }) : React.createElement("div", {
    className: "card"
  }, React.createElement(Empty, null, t.noSuppliers)));
}
function BazaarTab({
  t,
  lang,
  products,
  onEdit,
  onAdd
}) {
  const [q, setQ] = useState("");
  const bazaar = products.filter(p => p.type === "bazaar");
  const groups = groupBySupplier(bazaar);
  const rows = bazaar.filter(p => matchesSearch(p, norm(q)));
  const known = bazaar.filter(p => num(p.basePrice) > 0).length;
  return React.createElement(React.Fragment, null, React.createElement(Kpis, {
    items: [[t.kpi.suppliers, groups.length], [t.kpi.products, bazaar.length], [t.kpi.priceKnown, known], [t.kpi.priceUnknown, bazaar.length - known]]
  }), React.createElement("div", {
    className: "toolbar"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.search,
    value: q,
    onChange: e => setQ(e.target.value)
  }), React.createElement("button", {
    className: "btn-dark",
    "data-assist": "pricecheck.bazaar.add",
    onClick: () => onAdd("bazaar")
  }, t.add), React.createElement("button", {
    className: "btn-outline",
    onClick: () => productCsv(rows, "bazaar.csv")
  }, t.csv)), groups.length > 0 && React.createElement(SupplierCards, {
    groups: groups,
    onEdit: onEdit,
    t: t
  }), React.createElement(ProductTable, {
    t: t,
    lang: lang,
    rows: rows,
    onEdit: onEdit,
    emptyText: bazaar.length ? t.noProducts : t.bazaarEmpty
  }));
}
function orderMessage(lines) {
  return "გამარჯობა! Focacceria-ს შეკვეთა:\n" + lines.map(l => `• ${l.name} — ${qtyStr(l.qty)}${l.unit ? " " + l.unit : ""}${l.comment ? ` (${l.comment})` : ""}`).join("\n") + "\nგმადლობთ!";
}
function OrderLine({
  t,
  item,
  product,
  onChange,
  onRemove
}) {
  const [local, setLocal] = useState({
    qty: String(item.qty),
    unit: item.unit || "",
    comment: item.comment || ""
  });
  const focused = useRef(false);
  const timer = useRef(null);
  useEffect(() => {
    if (!focused.current) setLocal({
      qty: String(item.qty),
      unit: item.unit || "",
      comment: item.comment || ""
    });
  }, [item.qty, item.unit, item.comment]);
  const update = (field, value) => {
    const next = {
      ...local,
      [field]: value
    };
    setLocal(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => onChange(next), 700);
  };
  const flush = () => {
    focused.current = false;
    clearTimeout(timer.current);
    if (local.qty !== String(item.qty) || local.unit !== (item.unit || "") || local.comment !== (item.comment || "")) onChange(local);
  };
  const inputProps = {
    onFocus: () => {
      focused.current = true;
    },
    onBlur: flush
  };
  return React.createElement("div", {
    className: "order-line"
  }, React.createElement("div", {
    className: "order-line-top"
  }, React.createElement("div", null, React.createElement("div", {
    className: "strong"
  }, product?.name || `#${item.productId} (${t.deleted})`), React.createElement("div", {
    className: "order-line-meta"
  }, React.createElement("span", {
    className: "small muted"
  }, money(product?.basePrice)), product?.unit && React.createElement("span", {
    className: "chip"
  }, product.unit), item.source === "telegram" && React.createElement("span", {
    className: "chip tg",
    title: item.by
  }, "", t.fromTelegram))), React.createElement("button", {
    className: "x-btn",
    onClick: onRemove,
    title: "✕"
  }, "×")), React.createElement("div", {
    className: "order-line-inputs"
  }, React.createElement("input", {
    className: "input qty",
    inputMode: "decimal",
    value: local.qty,
    onChange: e => update("qty", e.target.value),
    ...inputProps,
    "aria-label": t.qty
  }), React.createElement("input", {
    className: "input unit",
    value: local.unit,
    onChange: e => update("unit", e.target.value),
    placeholder: "კგ",
    ...inputProps,
    "aria-label": t.unit
  }), React.createElement("input", {
    className: "input grow",
    value: local.comment,
    onChange: e => update("comment", e.target.value),
    placeholder: t.commentPh,
    ...inputProps
  })));
}
function OrdersTab({
  t,
  lang,
  products,
  order,
  orderOps
}) {
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const byId = useMemo(() => new Map(products.map(p => [p.id, p])), [products]);
  const inOrder = useMemo(() => new Set(order.items.map(i => i.productId)), [order]);
  const list = products.filter(p => matchesSearch(p, norm(q)) && (!type || p.type === type));
  const groups = useMemo(() => {
    const map = new Map();
    for (const it of order.items) {
      const p = byId.get(it.productId);
      const key = p?.supplier || "—";
      if (!map.has(key)) map.set(key, {
        supplier: key,
        items: [],
        phone: "",
        contactName: ""
      });
      const g = map.get(key);
      g.items.push(it);
      if (!g.phone && p?.phone) {
        g.phone = p.phone;
        g.contactName = p.contactName;
      }
    }
    return [...map.values()];
  }, [order, byId]);
  const total = order.items.reduce((s, it) => s + num(byId.get(it.productId)?.basePrice) * num(it.qty), 0);
  const toggle = p => orderOps(inOrder.has(p.id) ? [{
    op: "remove",
    productId: p.id
  }] : [{
    op: "set",
    productId: p.id,
    qty: 1,
    unit: ""
  }]);
  return React.createElement("div", {
    className: "orders"
  }, React.createElement("div", {
    className: "card orders-list"
  }, React.createElement("div", {
    className: "toolbar inner"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.searchProduct,
    value: q,
    onChange: e => setQ(e.target.value)
  }), React.createElement("select", {
    className: "input",
    value: type,
    onChange: e => setType(e.target.value)
  }, React.createElement("option", {
    value: ""
  }, t.all), React.createElement("option", {
    value: "distributor"
  }, t.typeDistributor), React.createElement("option", {
    value: "bazaar"
  }, t.typeBazaar))), React.createElement("div", {
    className: "orders-scroll"
  }, list.map(p => {
    const on = inOrder.has(p.id);
    return React.createElement("div", {
      className: "order-row" + (on ? " on" : ""),
      key: p.id
    }, React.createElement("div", {
      className: "order-row-main"
    }, React.createElement("div", {
      className: "strong"
    }, p.name), React.createElement("div", {
      className: "small muted"
    }, [p.supplier, lang === "en" && CAT_EN[p.category] ? CAT_EN[p.category] : p.category].filter(Boolean).join(" · "))), React.createElement("div", {
      className: "order-row-price"
    }, React.createElement("div", {
      className: "strong"
    }, money(p.basePrice)), p.unit && React.createElement("div", {
      className: "small muted"
    }, p.unit)), React.createElement("button", {
      className: "round-btn" + (on ? " on" : ""),
      onClick: () => toggle(p),
      "aria-label": on ? "remove" : "add"
    }, on ? "✓" : "+"));
  }), !list.length && React.createElement(Empty, null, products.length ? t.noProducts : t.noProductsYet))), React.createElement("div", {
    className: "card order-panel"
  }, React.createElement("div", {
    className: "order-panel-head"
  }, React.createElement("div", {
    className: "strong big",
    "data-assist": order.items.length ? undefined : "pricecheck.orders.send" // nothing to send yet: only the title
  }, t.order), order.items.length > 0 && React.createElement("button", {
    className: "btn-danger-outline",
    onClick: () => confirm(t.clearConfirm) && orderOps([{
      op: "clear"
    }])
  }, t.clear)), !order.items.length && React.createElement(Empty, null, t.orderEmpty, React.createElement("div", {
    className: "small muted hint"
  }, t.orderHint)), groups.map(g => {
    const lines = g.items.map(it => ({
      ...it,
      name: byId.get(it.productId)?.name || `#${it.productId}`
    }));
    const allSent = g.items.every(it => it.status === "sent");
    const someSent = g.items.some(it => it.status === "sent");
    const lastSent = g.items.map(it => it.sentAt).filter(Boolean).sort().pop();
    const ids = g.items.map(it => it.productId);
    return React.createElement("div", {
      className: "order-group",
      key: g.supplier
    }, React.createElement("div", {
      className: "order-group-head"
    }, React.createElement("div", null, React.createElement("div", {
      className: "strong"
    }, g.supplier), React.createElement("div", {
      className: "small muted"
    }, [g.contactName, g.phone].filter(Boolean).join(" "))), React.createElement("div", {
      className: "small muted"
    }, t.positions(g.items.length))), g.items.map(it => React.createElement(OrderLine, {
      key: it.productId,
      t: t,
      item: it,
      product: byId.get(it.productId),
      onChange: v => orderOps([{
        op: "set",
        productId: it.productId,
        qty: v.qty,
        unit: v.unit,
        comment: v.comment
      }]),
      onRemove: () => orderOps([{
        op: "remove",
        productId: it.productId
      }])
    })), React.createElement("div", {
      className: "order-group-actions",
      "data-assist": "pricecheck.orders.send"
    }, allSent && lastSent && React.createElement("div", {
      className: "sent-note"
    }, t.sentAt(fmtDate(lastSent))), !allSent && someSent && React.createElement("div", {
      className: "warn-note"
    }, t.resend), !waNumber(g.phone) && React.createElement("div", {
      className: "small muted"
    }, t.noPhone), React.createElement("a", {
      className: "btn-wa",
      href: waUrl(g.phone, orderMessage(lines)),
      target: "_blank",
      rel: "noopener",
      onClick: () => orderOps([{
        op: "sent",
        productIds: ids
      }])
    }, React.createElement(WaIcon, {
      size: 16
    }), " ", t.whatsappTo(g.supplier)), React.createElement("button", {
      className: "btn-green-outline",
      onClick: () => confirm(t.receivedConfirm(g.supplier)) && orderOps([{
        op: "received",
        productIds: ids
      }])
    }, t.received)));
  }), order.items.length > 0 && React.createElement("div", {
    className: "order-total"
  }, React.createElement("span", {
    className: "muted"
  }, t.estTotal), React.createElement("span", {
    className: "strong big"
  }, total.toFixed(2), "₾"))));
}
function LinesTable({
  t,
  rows
}) {
  return React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("tbody", null, rows.map((r, i) => React.createElement("tr", {
    key: i,
    className: "line-" + r.s
  }, React.createElement("td", null, r.n), React.createElement("td", {
    className: "nowrap"
  }, qtyStr(r.q), " ", r.u), React.createElement("td", {
    className: "nowrap strong"
  }, num(r.p).toFixed(2), "₾"), React.createElement("td", {
    className: "nowrap muted"
  }, r.b != null ? `${t.base}: ${num(r.b).toFixed(2)}₾` : ""), React.createElement("td", {
    className: "nowrap"
  }, React.createElement("span", {
    className: "status-dot s-" + r.s
  }, t.lineStatus[r.s] || r.s)))))));
}
function RecordCard({
  t,
  rec,
  children
}) {
  const [open, setOpen] = useState(false);
  const isOrder = rec.kind === "order";
  const bad = (rec.rows || []).filter(r => r.s === "high" || r.s === "low").length;
  return React.createElement("div", {
    className: "card record"
  }, React.createElement("div", {
    className: "record-head"
  }, React.createElement("div", null, React.createElement("div", {
    className: "strong"
  }, isOrder ? t.orderReceivedTitle(rec.supplier) : t.waybillNo(rec.number)), React.createElement("div", {
    className: "small muted"
  }, [!isOrder && rec.seller, rec.total && `${rec.total}₾`, rec.by && `${t.checkedBy}: ${rec.by}`, fmtDate(rec.decidedAt || rec.createdAt)].filter(Boolean).join(" · "))), React.createElement("span", {
    className: "status-pill st-" + rec.status
  }, t.status[rec.status] || rec.status)), (rec.status === "rejected" || rec.status === "resolved") && React.createElement("div", {
    className: "reason" + (rec.comment ? "" : " empty-reason")
  }, rec.comment ? React.createElement(React.Fragment, null, React.createElement("b", null, t.reason, ":"), " ", rec.comment) : t.noReason), rec.receivedItems?.length > 0 && React.createElement("div", {
    className: "small received-line"
  }, "", t.receivedFromOrder, ": ", rec.receivedItems.map(x => `${x.name} ${qtyStr(x.qty)}${x.unit ? " " + x.unit : ""}`).join(", ")), isOrder && React.createElement("div", {
    className: "small"
  }, rec.items.map(x => `${x.name} — ${qtyStr(x.qty)}${x.unit ? " " + x.unit : ""}${x.comment ? ` (${x.comment})` : ""}`).join(" · ")), !isOrder && rec.rows?.length > 0 && React.createElement("button", {
    className: "link-btn",
    onClick: () => setOpen(!open)
  }, t.lines(rec.rows.length), " ", bad > 0 && React.createElement("span", {
    className: "bad-count"
  }, "⚠ ", bad), " ", open ? "▴" : "▾"), open && React.createElement(LinesTable, {
    t: t,
    rows: rec.rows
  }), children && React.createElement("div", {
    className: "record-actions"
  }, children));
}
function recordSearch(rec, q) {
  if (!q) return true;
  return [rec.number, rec.seller, rec.supplier, rec.by, rec.comment, ...(rec.rows || []).map(r => r.n), ...(rec.items || []).map(x => x.name)].some(v => norm(v).includes(q));
}
function MistakesTab({
  t,
  log,
  logAction,
  refresh
}) {
  const [q, setQ] = useState("");
  const open = log.filter(r => r.kind !== "order" && r.status === "rejected");
  const resolved = log.filter(r => r.status === "resolved");
  const rows = open.filter(r => recordSearch(r, norm(q)));
  const amount = open.reduce((s, r) => s + num(r.total), 0);
  return React.createElement(React.Fragment, null, React.createElement(Kpis, {
    items: [[t.kpi.open, open.length], [t.kpi.sentToDistributor, open.filter(r => r.distributorSentAt).length], [t.kpi.resolved, resolved.length], [t.kpi.openAmount, amount ? `${amount.toFixed(2)}₾` : "—"]]
  }), React.createElement("div", {
    className: "toolbar"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.search,
    value: q,
    onChange: e => setQ(e.target.value)
  })), React.createElement("div", {
    className: "records"
  }, rows.map(rec => React.createElement(RecordCard, {
    key: rec.token,
    t: t,
    rec: rec
  }, rec.distributorSentAt && React.createElement("span", {
    className: "sent-note"
  }, t.distributorSent(fmtDate(rec.distributorSentAt))), React.createElement("a", {
    className: "btn-wa",
    href: `/wa/${rec.token}/d`,
    target: "_blank",
    rel: "noopener",
    onClick: () => setTimeout(refresh, 1500)
  }, React.createElement(WaIcon, {
    size: 16
  }), " ", rec.distributorSentAt ? t.sendAgain : t.sendDistributor), React.createElement("button", {
    className: "btn-dark",
    onClick: () => confirm(t.resolveConfirm) && logAction(rec.token, "resolve")
  }, t.markResolved))), !rows.length && React.createElement("div", {
    className: "card"
  }, React.createElement(Empty, null, open.length ? t.noProducts : t.mistakesEmpty))));
}
function HistoryTab({
  t,
  log,
  logAction,
  refresh
}) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const items = log.filter(r => r.status === "approved" || r.status === "resolved" || r.status === "received");
  const rows = items.filter(r => (!status || r.status === status) && recordSearch(r, norm(q)));
  const approved = items.filter(r => r.status === "approved");
  return React.createElement(React.Fragment, null, React.createElement(Kpis, {
    items: [[t.kpi.total, items.length], [t.kpi.approved, approved.length], [t.kpi.sentToAccountant, approved.filter(r => r.accountantSentAt).length], [t.kpi.ordersReceived, items.filter(r => r.status === "received").length]]
  }), React.createElement("div", {
    className: "toolbar"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.search,
    value: q,
    onChange: e => setQ(e.target.value)
  }), React.createElement("select", {
    className: "input grow",
    value: status,
    onChange: e => setStatus(e.target.value)
  }, React.createElement("option", {
    value: ""
  }, t.allStatuses), React.createElement("option", {
    value: "approved"
  }, t.status.approved), React.createElement("option", {
    value: "resolved"
  }, t.status.resolved), React.createElement("option", {
    value: "received"
  }, t.status.received))), React.createElement("div", {
    className: "records"
  }, rows.map(rec => React.createElement(RecordCard, {
    key: rec.token,
    t: t,
    rec: rec
  }, rec.status === "approved" && React.createElement(React.Fragment, null, rec.accountantSentAt && React.createElement("span", {
    className: "sent-note"
  }, t.accountantSent(fmtDate(rec.accountantSentAt))), React.createElement("a", {
    className: rec.accountantSentAt ? "btn-outline" : "btn-wa",
    href: `/wa/${rec.token}/a`,
    target: "_blank",
    rel: "noopener",
    onClick: () => setTimeout(refresh, 1500)
  }, React.createElement(WaIcon, {
    size: 16
  }), " ", rec.accountantSentAt ? t.sendAgain : t.sendAccountant)), rec.status === "resolved" && React.createElement(React.Fragment, null, rec.distributorSentAt && React.createElement("span", {
    className: "sent-note"
  }, t.distributorSent(fmtDate(rec.distributorSentAt))), React.createElement("button", {
    className: "btn-outline",
    onClick: () => logAction(rec.token, "reopen")
  }, t.reopen)))), !rows.length && React.createElement("div", {
    className: "card"
  }, React.createElement(Empty, null, t.historyEmpty))));
}
function DebtsTab({
  t
}) {
  return React.createElement("div", {
    className: "card soon"
  }, React.createElement("div", {
    className: "soon-icon"
  }, ""), React.createElement("div", {
    className: "strong big"
  }, t.debtsTitle), React.createElement("div", {
    className: "muted"
  }, t.debtsSoon));
}
const fmtQ = (v, d = 4) => v === null || v === undefined ? "—" : Number(v).toFixed(d);
const WRITEOFF = {
  ASSEMBLE: "ingredients",
  WRITEOFF_INGREDIENTS: "ingredients",
  INGREDIENTS: "ingredients",
  DIRECT: "product",
  WRITEOFF_PRODUCT: "product",
  PRODUCT: "product"
};
function SemiRecipe({
  t,
  item,
  byId,
  depth = 0
}) {
  const s = t.semi;
  const [open, setOpen] = useState({});
  const wo = WRITEOFF[String(item.writeoff || "").toUpperCase()];
  return React.createElement("div", {
    className: "semi-recipe" + (depth ? " nested" : "")
  }, React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini semi-lines"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", {
    className: "r"
  }, "№"), React.createElement("th", null, s.col.sku), React.createElement("th", null, s.col.product), React.createElement("th", null, s.col.unit), React.createElement("th", {
    className: "r"
  }, s.col.gross), React.createElement("th", {
    className: "r"
  }, s.col.grossKg), React.createElement("th", {
    className: "r"
  }, s.col.cold), React.createElement("th", {
    className: "r"
  }, s.col.netKg), React.createElement("th", {
    className: "r"
  }, s.col.heat), React.createElement("th", {
    className: "r"
  }, s.col.outKg), React.createElement("th", {
    className: "r"
  }, s.col.cost), React.createElement("th", {
    className: "r"
  }, s.col.perUnit), React.createElement("th", {
    className: "r"
  }, s.col.perKg))), React.createElement("tbody", null, item.lines.flatMap(l => {
    const sub = l.semi && byId.get(l.id);
    const isOpen = !!open[l.n];
    return [React.createElement("tr", {
      key: l.n,
      className: sub ? "semi-has" : "",
      onClick: sub ? () => setOpen({
        ...open,
        [l.n]: !isOpen
      }) : undefined
    }, React.createElement("td", {
      className: "r muted mono"
    }, l.n), React.createElement("td", {
      className: "muted mono small"
    }, l.sku || "—"), React.createElement("td", {
      className: "strong"
    }, sub && React.createElement("span", {
      className: "caret"
    }, isOpen ? "▾" : "▸"), l.name, l.semi && React.createElement("span", {
      className: "tag"
    }, s.semiTag)), React.createElement("td", {
      className: "muted"
    }, l.unit), React.createElement("td", {
      className: "r mono"
    }, fmtQ(l.gross, 3)), React.createElement("td", {
      className: "r mono"
    }, fmtQ(l.grossKg)), React.createElement("td", {
      className: "r mono"
    }, fmtQ(l.coldPct, 2), "%"), React.createElement("td", {
      className: "r mono"
    }, fmtQ(l.netKg)), React.createElement("td", {
      className: "r mono"
    }, fmtQ(l.heatPct, 2), "%"), React.createElement("td", {
      className: "r mono"
    }, fmtQ(l.outKg)), React.createElement("td", {
      className: "r mono"
    }, l.cost === null ? "—" : l.cost.toFixed(2)), React.createElement("td", {
      className: "r mono"
    }, l.unitCost === null ? "—" : l.unitCost.toFixed(2)), React.createElement("td", {
      className: "r mono"
    }, l.perKg === null ? "—" : l.perKg.toFixed(2))), sub && isOpen && React.createElement("tr", {
      key: l.n + ":sub",
      className: "sub"
    }, React.createElement("td", {
      colSpan: 13
    }, React.createElement("div", {
      className: "muted small semi-subhead"
    }, s.subOf(sub.name, qtyStr(sub.out), sub.unit)), React.createElement(SemiRecipe, {
      t: t,
      item: sub,
      byId: byId,
      depth: depth + 1
    })))];
  })), React.createElement("tfoot", null, React.createElement("tr", null, React.createElement("td", {
    colSpan: 5,
    className: "strong"
  }, s.total), React.createElement("td", {
    className: "r mono strong"
  }, fmtQ(item.grossKg)), React.createElement("td", null), React.createElement("td", {
    className: "r mono strong"
  }, fmtQ(item.netKg)), React.createElement("td", null), React.createElement("td", {
    className: "r mono strong"
  }, fmtQ(item.outKg)), React.createElement("td", {
    className: "r mono strong"
  }, item.cost === null ? "—" : item.cost.toFixed(2)), React.createElement("td", null), React.createElement("td", null))))), depth === 0 && React.createElement("div", {
    className: "semi-info small"
  }, React.createElement("span", null, s.norm, ": ", React.createElement("b", null, qtyStr(item.out), " ", item.unit)), React.createElement("span", null, s.output, ": ", React.createElement("b", null, fmtQ(item.outKg), " ", s.kg)), React.createElement("span", null, s.writeoff, ": ", React.createElement("b", null, wo ? s.writeoffNames[wo] : item.writeoff || "—")), React.createElement("span", null, s.cost, ": ", React.createElement("b", null, item.cost === null ? "—" : item.cost.toFixed(2) + " ₾")), item.from && React.createElement("span", null, s.validFrom, ": ", React.createElement("b", null, item.from.split("-").reverse().join(".")))));
}
function SemiTab({
  t,
  guard
}) {
  const s = t.semi;
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState("");
  const [open, setOpen] = useState("");
  const [sort, setSort] = useState({
    key: "name",
    dir: 1
  });
  const seq = useRef(0);
  const load = useCallback(async (fresh, tries = 0, last = null) => {
    const n = ++seq.current;
    setBusy(true);
    try {
      const r = await guard(() => api("/api/semi" + (fresh ? "?fresh=1" : "")));
      if (n !== seq.current) return;
      setData(r);
      setErr("");
      setBusy(false);
      if (r.pending > 0 && tries < 8 && r.pending !== last) setTimeout(() => {
        if (n === seq.current) load(false, tries + 1, r.pending);
      }, 1500);
    } catch (e) {
      if (n === seq.current) {
        setErr(e.message);
        setBusy(false);
      }
    }
  }, [guard]);
  useEffect(() => {
    load(false);
  }, [load]);
  if (!data) return React.createElement("div", {
    className: "card"
  }, err ? React.createElement("div", {
    className: "empty error-text"
  }, s.error, err) : React.createElement(Empty, null, t.loading));
  const byId = new Map(data.items.map(i => [i.id, i]));
  const qn = norm(q);
  const val = (i, k) => k === "name" ? i.name : i[k] ?? -1;
  const rows = data.items.filter(i => !qn || norm(i.name).includes(qn) || norm(i.sku).includes(qn)).sort((a, b) => {
    const x = val(a, sort.key),
      y = val(b, sort.key);
    return (typeof x === "string" ? x.localeCompare(y) : x - y) * sort.dir || a.name.localeCompare(b.name);
  });
  const head = (key, label, right) => React.createElement("th", {
    className: (right ? "r " : "") + "sortable" + (sort.key === key ? " on" : ""),
    onClick: () => setSort(sort.key === key ? {
      key,
      dir: -sort.dir
    } : {
      key,
      dir: key === "name" ? 1 : -1
    })
  }, label, React.createElement("span", {
    className: "sort-mark"
  }, sort.key === key ? sort.dir < 0 ? " ▼" : " ▲" : ""));
  const errors = Object.values(data.errors || {}).filter(Boolean).join(" · ");
  const withRecipe = data.items.filter(i => !i.noRecipe).length;
  return React.createElement(React.Fragment, null, React.createElement("div", {
    className: "kpis"
  }, React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.items), React.createElement("div", {
    className: "kpi-value"
  }, data.items.length)), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.withRecipe), React.createElement("div", {
    className: "kpi-value"
  }, withRecipe)), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.pending), React.createElement("div", {
    className: "kpi-value"
  }, data.pending ? data.pending : "✓"), data.pending > 0 && React.createElement("div", {
    className: "muted small"
  }, s.pendingNote))), errors && React.createElement("div", {
    className: "card notice error-text"
  }, s.error, errors), React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "toolbar inner"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: s.search,
    value: q,
    onChange: e => setQ(e.target.value)
  }), React.createElement("button", {
    className: "btn-outline",
    disabled: busy,
    onClick: () => load(true)
  }, t.stock.refresh)), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table usage-table semi-table"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", {
    className: "r"
  }, "#"), head("name", s.col.name), React.createElement("th", null, s.col.unit), head("out", s.col.norm, true), head("outKg", s.col.output, true), head("cost", s.col.recipeCost, true), head("perUnit", s.col.perUnitRow, true), head("perKg", s.col.perKgRow, true))), React.createElement("tbody", null, rows.flatMap((i, k) => [React.createElement("tr", {
    key: i.id,
    className: "usage-row" + (open === i.id ? " row-open" : ""),
    onClick: () => setOpen(open === i.id ? "" : i.id)
  }, React.createElement("td", {
    className: "r muted mono"
  }, k + 1), React.createElement("td", {
    className: "strong"
  }, React.createElement("span", {
    className: "caret"
  }, open === i.id ? "▾" : "▸"), i.name, i.sku && React.createElement("span", {
    className: "muted small"
  }, " · ", i.sku), i.noRecipe && React.createElement("span", {
    className: "tag"
  }, s.noRecipe)), React.createElement("td", {
    className: "muted"
  }, i.unit), React.createElement("td", {
    className: "r mono"
  }, i.out === null ? "—" : qtyStr(i.out)), React.createElement("td", {
    className: "r mono"
  }, i.outKg === undefined ? "—" : fmtQ(i.outKg) + " " + s.kg), React.createElement("td", {
    className: "r mono strong"
  }, i.cost === null || i.cost === undefined ? "—" : money(i.cost)), React.createElement("td", {
    className: "r mono"
  }, i.perUnit === null || i.perUnit === undefined ? "—" : money(i.perUnit)), React.createElement("td", {
    className: "r mono"
  }, i.perKg === null || i.perKg === undefined ? "—" : money(i.perKg))), open === i.id && React.createElement("tr", {
    key: i.id + ":r",
    className: "sub"
  }, React.createElement("td", {
    colSpan: 8
  }, i.noRecipe ? React.createElement("div", {
    className: "muted small"
  }, s.noRecipeLong) : React.createElement(SemiRecipe, {
    t: t,
    item: i,
    byId: byId
  })))])))), !rows.length && React.createElement(Empty, null, s.empty), React.createElement("div", {
    className: "muted small table-foot"
  }, s.note)));
}
const pad2 = n => String(n).padStart(2, "0");
const isoDay = d => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
function reportPresets(today) {
  const d = new Date(today + "T12:00:00");
  const wd = (d.getDay() + 6) % 7;
  const monday = new Date(d);
  monday.setDate(d.getDate() - wd);
  const first = new Date(d.getFullYear(), d.getMonth(), 1);
  const prevFirst = new Date(d.getFullYear(), d.getMonth() - 1, 1),
    prevLast = new Date(d.getFullYear(), d.getMonth(), 0);
  const yest = new Date(d);
  yest.setDate(d.getDate() - 1);
  return {
    today: [today, today],
    yesterday: [isoDay(yest), isoDay(yest)],
    week: [isoDay(monday), today],
    month: [isoDay(first), today],
    lastMonth: [isoDay(prevFirst), isoDay(prevLast)]
  };
}
const TYPE_KIND = type => type === "PREPARED" ? "semi" : type === "GOODS" ? "goods" : "other";
function UsageDetail({
  t,
  guard,
  item,
  range
}) {
  const d = t.report.det;
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    let live = true;
    setData(null);
    setErr("");
    const qs = new URLSearchParams({
      id: item.id,
      from: range[0],
      to: range[1]
    });
    guard(() => api("/api/report/usage/item?" + qs)).then(r => {
      if (live) setData(r);
    }).catch(e => {
      if (live) setErr(e.message);
    });
    return () => {
      live = false;
    };
  }, [guard, item.id, range[0], range[1]]);
  if (err) return React.createElement("div", {
    className: "usage-detail error-text"
  }, d.error, err);
  if (!data) return React.createElement("div", {
    className: "usage-detail muted small"
  }, t.loading);
  const u = data.unit || item.unit;
  const fmtDay = day => day.split("-").reverse().join(".");
  const restockQty = data.restocks.reduce((a, x) => a + x.qty, 0);
  return React.createElement("div", {
    className: "usage-detail"
  }, React.createElement("div", {
    className: "usage-block"
  }, React.createElement("div", {
    className: "section-title"
  }, d.restocks), data.errors?.restocks && React.createElement("div", {
    className: "error-text small"
  }, d.error, data.errors.restocks), data.restocks.length ? React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, d.col.day), React.createElement("th", null, d.col.num), React.createElement("th", null, d.col.supplier), React.createElement("th", {
    className: "r"
  }, d.col.qty), React.createElement("th", {
    className: "r"
  }, d.col.price), React.createElement("th", {
    className: "r"
  }, d.col.sum))), React.createElement("tbody", null, data.restocks.map((x, i) => React.createElement("tr", {
    key: x.num + ":" + i
  }, React.createElement("td", {
    className: "nowrap mono"
  }, fmtDay(x.day)), React.createElement("td", {
    className: "mono"
  }, x.num || "—"), React.createElement("td", null, x.supplier || "—"), React.createElement("td", {
    className: "r mono nowrap strong"
  }, qtyStr(x.qty), " ", u), React.createElement("td", {
    className: "r mono nowrap"
  }, money(x.price)), React.createElement("td", {
    className: "r mono nowrap"
  }, money(x.sum))))), React.createElement("tfoot", null, React.createElement("tr", null, React.createElement("td", {
    colSpan: 3,
    className: "strong"
  }, d.restockTotal(data.restocks.length, qtyStr(restockQty) + " " + u)), React.createElement("td", null), React.createElement("td", null), React.createElement("td", {
    className: "r mono nowrap strong"
  }, money(data.restocks.reduce((a, x) => a + x.sum, 0))))))) : React.createElement("div", {
    className: "muted small"
  }, d.noRestocks)), React.createElement("div", {
    className: "usage-block"
  }, React.createElement("div", {
    className: "section-title"
  }, d.dishes), data.errors?.dishes && React.createElement("div", {
    className: "error-text small"
  }, d.error, data.errors.dishes), data.dishes.length ? React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, d.col.dish), React.createElement("th", {
    className: "r"
  }, d.col.used), React.createElement("th", {
    className: "r"
  }, d.col.cost), React.createElement("th", {
    className: "r"
  }, d.col.share))), React.createElement("tbody", null, data.dishes.map(x => React.createElement("tr", {
    key: x.name
  }, React.createElement("td", null, x.name), React.createElement("td", {
    className: "r mono nowrap strong"
  }, qtyStr(x.qty), " ", u), React.createElement("td", {
    className: "r mono nowrap"
  }, money(x.cost)), React.createElement("td", {
    className: "r mono nowrap"
  }, data.used.qty ? (x.qty / data.used.qty * 100).toFixed(1) + "%" : "—")))), React.createElement("tfoot", null, React.createElement("tr", null, React.createElement("td", {
    className: "strong"
  }, d.usedTotal), React.createElement("td", {
    className: "r mono nowrap strong"
  }, qtyStr(data.used.qty), " ", u), React.createElement("td", {
    className: "r mono nowrap strong"
  }, money(data.used.cost)), React.createElement("td", null))))) : React.createElement("div", {
    className: "muted small"
  }, d.noDishes)));
}
function ReportTab({
  t,
  guard
}) {
  const r = t.report;
  const todayStr = isoDay(new Date());
  const presets = reportPresets(todayStr);
  const [range, setRange] = useState(presets.month);
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState("");
  const [group, setGroup] = useState("");
  const [kind, setKind] = useState("");
  const [sort, setSort] = useState({
    key: "qty",
    dir: -1
  });
  const [open, setOpen] = useState("");
  const seq = useRef(0);
  const load = useCallback(async fresh => {
    const n = ++seq.current;
    setBusy(true);
    const qs = new URLSearchParams({
      from: range[0],
      to: range[1]
    });
    if (fresh) qs.set("fresh", "1");
    try {
      const res = await guard(() => api("/api/report/usage?" + qs));
      if (n === seq.current) {
        setData(res);
        setErr("");
      }
    } catch (e) {
      if (n === seq.current) setErr(e.message);
    }
    if (n === seq.current) setBusy(false);
  }, [guard, range[0], range[1]]);
  useEffect(() => {
    load(false);
  }, [load]);
  const preset = Object.keys(presets).find(k => presets[k][0] === range[0] && presets[k][1] === range[1]) || "";
  const setFrom = v => v && setRange([v, v > range[1] ? v : range[1]]);
  const setTo = v => v && setRange([v < range[0] ? v : range[0], v > todayStr ? todayStr : v]);
  const toolbar = React.createElement("div", {
    className: "toolbar stock-days report-days"
  }, React.createElement("div", {
    className: "segmented"
  }, ["today", "yesterday", "week", "month", "lastMonth"].map(k => React.createElement("button", {
    key: k,
    className: preset === k ? "on" : "",
    onClick: () => setRange(presets[k])
  }, r.presets[k]))), React.createElement("input", {
    type: "date",
    className: "input",
    "aria-label": r.from,
    title: r.from,
    max: todayStr,
    value: range[0],
    onChange: e => setFrom(e.target.value)
  }), React.createElement("span", {
    className: "muted"
  }, "–"), React.createElement("input", {
    type: "date",
    className: "input",
    "aria-label": r.to,
    title: r.to,
    max: todayStr,
    value: range[1],
    onChange: e => setTo(e.target.value)
  }), busy && React.createElement("span", {
    className: "muted small"
  }, t.loading));
  if (!data) {
    return React.createElement(React.Fragment, null, toolbar, React.createElement("div", {
      className: "card"
    }, err ? React.createElement("div", {
      className: "empty error-text"
    }, r.error, err) : React.createElement(Empty, null, t.loading)));
  }
  const days = data.days || 0;
  const total = data.total || 0;
  const groups = [...new Set(data.items.map(i => i.group).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  const qn = norm(q);
  const value = (i, key) => key === "avg" ? days ? i.qty / days : 0 : key === "share" ? total ? i.cost / total : 0 : i[key];
  const rows = data.items.filter(i => !qn || norm(i.name).includes(qn) || norm(i.group).includes(qn)).filter(i => !group || i.group === group).filter(i => !kind || TYPE_KIND(i.type) === kind).sort((a, b) => {
    const x = value(a, sort.key),
      y = value(b, sort.key);
    const c = typeof x === "string" ? String(x).localeCompare(String(y)) : x - y;
    return c * sort.dir || a.name.localeCompare(b.name);
  });
  const shownCost = rows.reduce((a, i) => a + i.cost, 0);
  const head = (key, label, right) => React.createElement("th", {
    className: (right ? "r " : "") + "sortable" + (sort.key === key ? " on" : ""),
    "aria-sort": sort.key === key ? sort.dir < 0 ? "descending" : "ascending" : "none",
    onClick: () => setSort(sort.key === key ? {
      key,
      dir: -sort.dir
    } : {
      key,
      dir: typeof value(data.items[0] || {}, key) === "string" ? 1 : -1
    })
  }, label, React.createElement("span", {
    className: "sort-mark"
  }, sort.key === key ? sort.dir < 0 ? " ▼" : " ▲" : ""));
  const exportCsv = () => downloadCsv(`usage-${range[0]}_${range[1]}.csv`, [r.col.name, r.col.group, r.col.unit, r.col.qty, r.col.cost, r.col.avg, r.col.share], rows.map(i => [i.name, i.group, i.unit, i.qty, i.cost, days ? Math.round(i.qty / days * 1000) / 1000 : "", total ? Math.round(i.cost / total * 10000) / 100 : ""]));
  return React.createElement(React.Fragment, null, toolbar, React.createElement("div", {
    className: "kpis"
  }, React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, r.kpi.cost), React.createElement("div", {
    className: "kpi-value"
  }, money(total))), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, r.kpi.items), React.createElement("div", {
    className: "kpi-value"
  }, data.items.length)), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, r.kpi.days), React.createElement("div", {
    className: "kpi-value"
  }, days)), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, r.kpi.perDay), React.createElement("div", {
    className: "kpi-value"
  }, days ? money(total / days) : "—"))), err && React.createElement("div", {
    className: "card notice error-text"
  }, r.error, err), React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "toolbar inner"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: r.search,
    value: q,
    onChange: e => setQ(e.target.value)
  }), React.createElement("select", {
    className: "input",
    value: group,
    onChange: e => setGroup(e.target.value),
    "aria-label": r.col.group
  }, React.createElement("option", {
    value: ""
  }, r.allGroups), groups.map(g => React.createElement("option", {
    key: g,
    value: g
  }, g))), React.createElement("select", {
    className: "input",
    value: kind,
    onChange: e => setKind(e.target.value),
    "aria-label": r.type
  }, React.createElement("option", {
    value: ""
  }, r.kinds.all), React.createElement("option", {
    value: "goods"
  }, r.kinds.goods), React.createElement("option", {
    value: "semi"
  }, r.kinds.semi), React.createElement("option", {
    value: "other"
  }, r.kinds.other)), React.createElement("select", {
    className: "input",
    value: sort.key + ":" + sort.dir,
    "aria-label": r.sortBy,
    onChange: e => {
      const [key, dir] = e.target.value.split(":");
      setSort({
        key,
        dir: Number(dir)
      });
    }
  }, React.createElement("option", {
    value: "qty:-1"
  }, r.sorts.most), React.createElement("option", {
    value: "qty:1"
  }, r.sorts.least), React.createElement("option", {
    value: "cost:-1"
  }, r.sorts.costMost), React.createElement("option", {
    value: "cost:1"
  }, r.sorts.costLeast)), React.createElement("button", {
    className: "btn-outline",
    "data-assist": "pricecheck.report.csv",
    onClick: exportCsv
  }, t.csv), React.createElement("button", {
    className: "btn-outline",
    disabled: busy,
    onClick: () => load(true)
  }, t.stock.refresh)), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table usage-table"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", {
    className: "r"
  }, "#"), head("name", r.col.name), head("group", r.col.group), React.createElement("th", null, r.col.unit), head("qty", r.col.qty, true), head("cost", r.col.cost, true), head("avg", r.col.avg, true), head("share", r.col.share, true))), React.createElement("tbody", null, rows.flatMap((i, k) => [React.createElement("tr", {
    key: i.id,
    className: "usage-row" + (open === i.id ? " row-open" : ""),
    onClick: () => setOpen(open === i.id ? "" : i.id)
  }, React.createElement("td", {
    className: "r muted mono"
  }, k + 1), React.createElement("td", {
    className: "strong"
  }, React.createElement("span", {
    className: "caret"
  }, open === i.id ? "▾" : "▸"), i.name, TYPE_KIND(i.type) === "semi" && React.createElement("span", {
    className: "tag"
  }, r.semiTag)), React.createElement("td", {
    className: "muted"
  }, i.group || "—"), React.createElement("td", {
    className: "muted"
  }, i.unit), React.createElement("td", {
    className: "r mono nowrap strong"
  }, qtyStr(i.qty)), React.createElement("td", {
    className: "r mono nowrap"
  }, money(i.cost)), React.createElement("td", {
    className: "r mono nowrap"
  }, days ? qtyStr(i.qty / days) : "—"), React.createElement("td", {
    className: "r mono nowrap"
  }, total ? (i.cost / total * 100).toFixed(1) + "%" : "—")), open === i.id && React.createElement("tr", {
    key: i.id + ":d",
    className: "sub"
  }, React.createElement("td", {
    colSpan: 8
  }, React.createElement(UsageDetail, {
    t: t,
    guard: guard,
    item: i,
    range: range
  })))])), rows.length > 0 && React.createElement("tfoot", null, React.createElement("tr", null, React.createElement("td", null), React.createElement("td", {
    className: "strong"
  }, r.totalRow(rows.length)), React.createElement("td", null), React.createElement("td", null), React.createElement("td", null), React.createElement("td", {
    className: "r mono nowrap strong"
  }, money(shownCost)), React.createElement("td", null), React.createElement("td", {
    className: "r mono nowrap"
  }, total ? (shownCost / total * 100).toFixed(1) + "%" : "—"))))), !rows.length && React.createElement(Empty, null, r.empty), React.createElement("div", {
    className: "muted small table-foot"
  }, r.note)));
}
const PRIORITIES = ["red", "yellow", "cyan"];
const PRIO_RANK = {
  red: 0,
  yellow: 1,
  cyan: 2
};
const MAX_STOCK_ROWS = 300;
const isLow = it => it.min !== null && it.live <= it.min;
function PrioPicker({
  t,
  value,
  onChange,
  readOnly
}) {
  return React.createElement("div", {
    className: "prio-pick"
  }, PRIORITIES.map(p => React.createElement("button", {
    key: p,
    className: "prio-dot p-" + p + (value === p ? " on" : ""),
    title: t.stock.prioNames[p],
    disabled: readOnly,
    "aria-label": t.stock.prioNames[p],
    "aria-pressed": value === p,
    onClick: () => onChange(value === p ? "" : p)
  })));
}
function NumInput({
  value,
  placeholder,
  title,
  onSave
}) {
  const shown = value === null || value === undefined ? "" : qtyStr(value);
  const [v, setV] = useState(shown);
  useEffect(() => setV(shown), [shown]);
  const commit = () => {
    if (v.trim() !== shown) onSave(v.trim());
  };
  return React.createElement("input", {
    className: "input num-input mono",
    inputMode: "decimal",
    value: v,
    placeholder: placeholder,
    title: title,
    onChange: e => setV(e.target.value),
    onBlur: commit,
    onKeyDown: e => {
      if (e.key === "Enter") e.target.blur();
      if (e.key === "Escape") {
        setV(shown);
      }
    }
  });
}
function StockLink({
  t,
  item,
  products,
  onSave,
  readOnly
}) {
  const [editing, setEditing] = useState(false);
  if (editing) {
    const value = item.noLink ? "none" : item.link && !item.link.auto ? String(item.link.id) : "";
    return React.createElement("select", {
      className: "input link-select",
      autoFocus: true,
      value: value,
      onBlur: () => setEditing(false),
      onChange: e => {
        setEditing(false);
        onSave(e.target.value);
      }
    }, React.createElement("option", {
      value: ""
    }, t.stock.autoOpt), React.createElement("option", {
      value: "none"
    }, t.stock.unlinkOpt), products.map(p => React.createElement("option", {
      key: p.id,
      value: p.id
    }, p.name)));
  }
  return React.createElement("div", {
    className: "muted small"
  }, item.link ? React.createElement(React.Fragment, null, t.stock.linked, " ", item.link.name, item.link.auto && React.createElement("span", {
    className: "tag"
  }, t.stock.autoLinked)) : t.stock.noLink, !readOnly && React.createElement(React.Fragment, null, " ", React.createElement("button", {
    className: "link-btn",
    onClick: () => setEditing(true)
  }, t.stock.changeLink)));
}
const signed = n => (n > 0 ? "+" : "") + qtyStr(n);
const isZero = n => Math.abs(num(n)) < 0.0005;
const dmy = day => day ? String(day).slice(0, 10).split("-").reverse().join(".") : "";
const stampStr = at => at ? dmy(at) + (at.slice(11, 16) && at.slice(11, 16) !== "00:00" ? " " + at.slice(11, 16) : "") : "";
const shiftDay = (day, n) => new Date(Date.parse(day + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);
const XLSX_URL = "/vendor/xlsx-0.20.3.full.min.js"; // our own copy (task 0.12): the pages load nothing from other sites
let xlsxLoading = null;
function loadXlsx() {
  if (window.XLSX) return Promise.resolve(window.XLSX);
  if (!xlsxLoading) {
    xlsxLoading = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = XLSX_URL;
      s.onload = () => window.XLSX ? resolve(window.XLSX) : reject(new Error("xlsx"));
      s.onerror = () => {
        xlsxLoading = null;
        reject(new Error("xlsx"));
      };
      document.head.appendChild(s);
    });
  }
  return xlsxLoading;
}
async function exportStocktake(t, items, today) {
  const X = await loadXlsx();
  const h = t.stock.my.xl;
  const aoa = [[h.name, h.group, h.unit, "Syrve", "MyStorage", h.counted, "ID"], ...items.map(it => [it.name, it.group || "", it.unit, it.syrveAll ?? it.syrve, it.my === null ? "" : it.my, "", it.id])];
  const ws = X.utils.aoa_to_sheet(aoa);
  ws["!cols"] = [{
    wch: 42
  }, {
    wch: 18
  }, {
    wch: 8
  }, {
    wch: 10
  }, {
    wch: 11
  }, {
    wch: 12
  }, {
    wch: 38
  }];
  const wb = X.utils.book_new();
  X.utils.book_append_sheet(wb, ws, h.sheet);
  X.writeFile(wb, `focacceria-stocktake-${today}.xlsx`);
}
const COUNTED_RE = /ფაქტიური|counted/i;
function sheetDate(v) {
  if (typeof v === "number" && v > 30000 && v < 80000) return new Date(Date.UTC(1899, 11, 30) + Math.round(v) * 86400000).toISOString().slice(0, 10);
  const s = String(v ?? "").trim();
  let m = s.match(/^(\d{1,2})[./-](\d{1,2})[./-](\d{4})/);
  if (m) return `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`;
  m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? `${m[1]}-${m[2]}-${m[3]}` : "";
}
function parseStocktake(sheets) {
  const rows = [];
  let date = "",
    syrveForm = false,
    used = 0;
  const find = (row, re) => (row || []).findIndex(c => re.test(String(c ?? "").trim()));
  for (const aoa of sheets) {
    const h = aoa.findIndex(r => (r || []).some(c => COUNTED_RE.test(String(c ?? ""))));
    if (h < 0) continue;
    if (!date) {
      for (const r of aoa.slice(0, h)) {
        const k = find(r, /თარიღ|^date/i);
        if (k < 0) continue;
        for (const c of r.slice(k + 1)) {
          date = sheetDate(c);
          if (date) break;
        }
        if (date) break;
      }
    }
    const cc = find(aoa[h], COUNTED_RE);
    let ci = find(aoa[h], /^id$/i),
      cn = find(aoa[h], /პროდუქტი|product|name/i),
      first = h + 1,
      form = false;
    if (ci < 0 && cn < 0) {
      for (let k = h; k < Math.min(h + 3, aoa.length); k++) {
        const j = find(aoa[k], /^დასახელება$/i);
        if (j >= 0) {
          cn = j;
          first = k + 1;
          form = true;
          break;
        }
      }
    }
    if (ci < 0 && cn < 0) continue;
    used++;
    if (form) syrveForm = true;
    for (const r of aoa.slice(first)) {
      if (!r) continue;
      const id = ci >= 0 ? String(r[ci] ?? "").trim() : "",
        name = cn >= 0 ? String(r[cn] ?? "").trim() : "";
      if (!id && !name) continue;
      let counted = String(r[cc] ?? "").trim();
      if (/^დასახელება$/i.test(name) || COUNTED_RE.test(counted)) continue;
      if (form && counted === "") counted = "0";
      rows.push({
        id,
        name,
        counted
      });
    }
  }
  return {
    rows,
    date,
    syrveForm,
    sheets: used
  };
}
const MAX_KEEP = 3 * 1024 * 1024;
function toBase64(buf) {
  const b = new Uint8Array(buf);
  let s = "";
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
  return btoa(s);
}
async function readStocktake(file) {
  const X = await loadXlsx();
  const buf = await file.arrayBuffer();
  const wb = X.read(buf, {
    type: "array"
  });
  const res = parseStocktake(wb.SheetNames.map(n => X.utils.sheet_to_json(wb.Sheets[n], {
    header: 1,
    raw: true,
    defval: ""
  })));
  if (!res.sheets) throw new Error("no_header");
  res.data = buf.byteLength <= MAX_KEEP ? toBase64(buf) : "";
  return res;
}
function ImportModal({
  t,
  guard,
  today,
  started,
  onDone,
  onClose
}) {
  const s = t.stock.my;
  const [rows, setRows] = useState(null);
  const [file, setFile] = useState("");
  const [info, setInfo] = useState(null);
  const [day, setDay] = useState(today);
  const [mode, setMode] = useState("open");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const pick = async e => {
    const f = e.target.files[0];
    if (!f) return;
    setErr("");
    setRows(null);
    setInfo(null);
    try {
      const res = await readStocktake(f);
      setRows(res.rows);
      setFile(f.name);
      const fromFile = !!res.date && res.date <= today;
      if (fromFile) setDay(res.date);
      setInfo({
        syrveForm: res.syrveForm,
        sheets: res.sheets,
        dateFromFile: fromFile,
        data: res.data
      });
    } catch (x) {
      setErr(s.errors[x.message] || x.message);
    }
  };
  const counted = rows ? rows.filter(r => r.counted !== "").length : 0;
  const go = async () => {
    setBusy(true);
    setErr("");
    try {
      onDone(await guard(() => api("/api/stock/my", {
        action: "import",
        day,
        mode,
        file,
        rows,
        data: info?.data || undefined
      })));
    } catch (x) {
      setErr(s.errors[x.message] || x.message);
      setBusy(false);
    }
  };
  return React.createElement("div", {
    className: "modal-back",
    onMouseDown: e => e.target === e.currentTarget && onClose()
  }, React.createElement("div", {
    className: "card modal"
  }, React.createElement("div", {
    className: "modal-head"
  }, React.createElement("div", {
    className: "strong big"
  }, s.importTitle), React.createElement("button", {
    className: "x-plain",
    onClick: onClose
  }, "×")), React.createElement("div", {
    className: "muted small my-import-note"
  }, started ? s.importLater : s.importFirst), React.createElement("label", {
    className: "field"
  }, React.createElement("span", {
    className: "field-label"
  }, s.file), React.createElement("input", {
    className: "input",
    type: "file",
    accept: ".xlsx,.xls,.csv",
    onChange: pick
  })), rows && React.createElement("div", {
    className: "small"
  }, s.readRows(rows.length, counted)), info?.syrveForm && React.createElement("div", {
    className: "muted small"
  }, s.formNote(info.sheets)), info?.data && React.createElement("div", {
    className: "muted small"
  }, s.fileKept), React.createElement("div", {
    className: "my-import-when"
  }, React.createElement("label", {
    className: "field"
  }, React.createElement("span", {
    className: "field-label"
  }, s.countDay), React.createElement("input", {
    className: "input",
    type: "date",
    max: today,
    value: day,
    onChange: e => {
      setDay(e.target.value || today);
      setInfo(i => i && {
        ...i,
        dateFromFile: false
      });
    }
  }), info?.dateFromFile && React.createElement("span", {
    className: "muted small"
  }, s.dateFromFile)), React.createElement("div", {
    className: "segmented"
  }, ["open", "close"].map(m => React.createElement("button", {
    key: m,
    className: mode === m ? "on" : "",
    onClick: () => setMode(m)
  }, s.modes[m])))), err && React.createElement("div", {
    className: "error-text small"
  }, err), React.createElement("div", {
    className: "my-foot"
  }, React.createElement("button", {
    className: "btn-outline",
    onClick: onClose
  }, s.cancel), React.createElement("button", {
    className: "btn-dark",
    disabled: busy || !counted,
    onClick: go
  }, busy ? t.loading : s.doImport))));
}
function ProdLinks({
  t,
  prods,
  products,
  readOnly,
  onSave
}) {
  const s = t.stock.my;
  const [adding, setAdding] = useState(false);
  const pById = new Map(products.map(p => [p.id, p]));
  return React.createElement("div", {
    className: "rs-prods"
  }, React.createElement("span", {
    className: "muted small"
  }, prods.length ? s.prods : s.noProds), prods.map(id => {
    const p = pById.get(id);
    return React.createElement("span", {
      key: id,
      className: "chip"
    }, p ? p.name : "#" + id, p && React.createElement("span", {
      className: "muted"
    }, " · ", p.supplier || "—", " · ", p.code || s.noCode), !readOnly && React.createElement("button", {
      className: "chip-x",
      title: s.remove,
      "aria-label": s.remove,
      onClick: () => onSave(prods.filter(x => x !== id))
    }, "✕"));
  }), !readOnly && (adding ? React.createElement("select", {
    className: "input link-select",
    autoFocus: true,
    value: "",
    onBlur: () => setAdding(false),
    onChange: e => {
      setAdding(false);
      if (e.target.value) onSave([...prods, Number(e.target.value)]);
    }
  }, React.createElement("option", {
    value: ""
  }, "—"), products.filter(p => !prods.includes(p.id)).map(p => React.createElement("option", {
    key: p.id,
    value: p.id
  }, p.name, p.supplier ? " · " + p.supplier : ""))) : React.createElement("button", {
    className: "link-btn",
    onClick: () => setAdding(true)
  }, s.add)));
}
function MyItemDetail({
  t,
  guard,
  item,
  t0,
  today,
  products,
  onSaveProds
}) {
  const s = t.stock.my;
  const [from, setFrom] = useState(() => {
    const d = shiftDay(today, -30);
    return t0 && t0 > d ? t0 : d;
  });
  const [to, setTo] = useState(today);
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const load = useCallback(async () => {
    try {
      setD(await guard(() => api(`/api/stock/my/item?id=${encodeURIComponent(item.id)}&from=${from}&to=${to}`)));
      setErr("");
    } catch (e) {
      setErr(e.message);
    }
  }, [guard, item.id, from, to]);
  useEffect(() => {
    load();
  }, [load]);
  const u = item.unit,
    p = item.myParts;
  const detail = m => {
    if (m.kind === "in") return React.createElement(React.Fragment, null, "№ ", m.n, " · ", m.seller, " — ", m.name, " ", React.createElement("span", {
      className: "mono"
    }, qtyStr(m.raw), " ", m.rawUnit), m.how && s.how[m.how] && React.createElement("span", {
      className: "tag"
    }, s.how[m.how]));
    if (m.kind === "buy") return React.createElement(React.Fragment, null, m.by, " — ", m.name, " ", React.createElement("span", {
      className: "mono"
    }, m.raw === null ? "" : qtyStr(m.raw), " ", m.rawUnit), m.total ? React.createElement("span", {
      className: "muted"
    }, " · ", qtyStr(m.total), " ₾") : null);
    if (m.kind === "cook") return React.createElement(React.Fragment, null, m.by, " — ", m.name);
    if (m.kind === "used") return React.createElement(React.Fragment, null, m.by, " — ", s.usedFor(m.name));
    if (m.kind === "sale" && m.semi) return React.createElement("span", {
      className: "muted"
    }, s.moveNote.semiSale);
    if (m.kind === "edit") return React.createElement(React.Fragment, null, m.from === null ? "—" : qtyStr(m.from), " → ", qtyStr(m.to), " ", u, m.note && React.createElement("span", {
      className: "tag"
    }, m.note.startsWith("= ") ? s.fromTake(dmy(m.note.slice(2))) : m.note));
    return React.createElement("span", {
      className: "muted"
    }, s.moveNote[m.kind]);
  };
  return React.createElement("div", {
    className: "rs-detail"
  }, p && React.createElement("div", {
    className: "rs-sum"
  }, React.createElement("div", null, React.createElement("div", {
    className: "rs-line"
  }, React.createElement("span", null, s.parts.base), React.createElement("span", {
    className: "mono"
  }, p.base === null ? "—" : qtyStr(p.base) + " " + u)), React.createElement("div", {
    className: "rs-line"
  }, React.createElement("span", null, s.parts.in), React.createElement("span", {
    className: "mono"
  }, "+", qtyStr(p.in), " ", u)), React.createElement("div", {
    className: "rs-line"
  }, React.createElement("span", null, s.parts.buy), React.createElement("span", {
    className: "mono"
  }, "+", qtyStr(p.buy || 0), " ", u)), React.createElement("div", {
    className: "rs-line"
  }, React.createElement("span", null, s.parts.cook), React.createElement("span", {
    className: "mono"
  }, signed(p.cook || 0), " ", u)), React.createElement("div", {
    className: "rs-line"
  }, React.createElement("span", null, s.parts.sale), React.createElement("span", {
    className: "mono"
  }, "−", qtyStr(p.sale), " ", u)), React.createElement("div", {
    className: "rs-line"
  }, React.createElement("span", null, s.parts.wo), React.createElement("span", {
    className: "mono"
  }, "−", qtyStr(p.wo), " ", u)), React.createElement("div", {
    className: "rs-line"
  }, React.createElement("span", null, s.parts.edit), React.createElement("span", {
    className: "mono"
  }, signed(p.edit), " ", u)), React.createElement("div", {
    className: "rs-line strong"
  }, React.createElement("span", null, "MyStorage"), React.createElement("span", {
    className: "mono"
  }, qtyStr(item.my), " ", u)))), p && p.warn > 0 && React.createElement("div", {
    className: "warn-line small"
  }, s.warn(p.warn)), t0 ? React.createElement("div", {
    className: "toolbar my-range"
  }, React.createElement("span", {
    className: "muted small"
  }, s.period), React.createElement("input", {
    type: "date",
    className: "input",
    min: t0,
    max: to,
    value: from,
    onChange: e => setFrom(e.target.value || t0)
  }), React.createElement("span", {
    className: "muted"
  }, "—"), React.createElement("input", {
    type: "date",
    className: "input",
    min: from,
    max: today,
    value: to,
    onChange: e => setTo(e.target.value || today)
  })) : React.createElement("div", {
    className: "muted small"
  }, s.notStartedItem), err && React.createElement("div", {
    className: "error-text small"
  }, err), !d ? React.createElement("div", {
    className: "muted small"
  }, t.loading) : t0 && (d.moves.length ? React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini my-moves"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, s.col.date), React.createElement("th", null, s.col.move), React.createElement("th", null, s.col.detail), React.createElement("th", {
    className: "r"
  }, s.col.change), React.createElement("th", {
    className: "r"
  }, s.col.after))), React.createElement("tbody", null, d.moves.map((m, i) => React.createElement("tr", {
    key: i
  }, React.createElement("td", {
    className: "nowrap mono"
  }, m.kind === "sale" || m.kind === "wo" ? dmy(m.at) : stampStr(m.at)), React.createElement("td", {
    className: "nowrap"
  }, React.createElement("span", {
    className: "pill mv-" + m.kind
  }, s.kinds[m.kind])), React.createElement("td", null, detail(m)), React.createElement("td", {
    className: "r mono nowrap"
  }, m.qty === null ? React.createElement("span", {
    className: "red-text",
    title: s.warnLine
  }, "⚠") : m.kind === "start" ? qtyStr(m.qty) + " " + u : signed(m.qty) + " " + u), React.createElement("td", {
    className: "r mono nowrap strong"
  }, qtyStr(m.after), " ", u)))))) : React.createElement("div", {
    className: "muted small"
  }, s.noMoves)), React.createElement(ProdLinks, {
    t: t,
    prods: d?.prods || [],
    products: products,
    onSave: async list => {
      await onSaveProds(list);
      load();
    }
  }));
}
function MissBlock({
  t,
  take,
  side,
  lines,
  onAct
}) {
  const s = t.stock.my;
  return React.createElement("div", {
    className: "card my-miss"
  }, React.createElement("div", {
    className: "my-miss-head"
  }, React.createElement("div", null, React.createElement("b", null, side === "s" ? s.missSyrve : s.missMy), " ", React.createElement("span", {
    className: "muted small"
  }, "· ", s.takeOf(dmy(take.day), s.modes[take.mode]), " · ", lines.length)), React.createElement("button", {
    className: "btn-outline",
    onClick: () => onAct({
      action: "confirm",
      take: take.id,
      side,
      ids: lines.map(l => l.id)
    })
  }, s.confirmAll)), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, s.col.product), React.createElement("th", {
    className: "r"
  }, s.col.counted), React.createElement("th", {
    className: "r"
  }, side === "s" ? "Syrve" : "MyStorage"), React.createElement("th", {
    className: "r"
  }, s.col.diff), React.createElement("th", null))), React.createElement("tbody", null, lines.map(l => React.createElement("tr", {
    key: l.id
  }, React.createElement("td", {
    className: "strong"
  }, l.name), React.createElement("td", {
    className: "r mono nowrap"
  }, qtyStr(l.counted), " ", l.unit), React.createElement("td", {
    className: "r mono nowrap"
  }, qtyStr(l.other), " ", l.unit), React.createElement("td", {
    className: "r mono nowrap " + (l.diff < 0 ? "red-text" : "s-ok")
  }, signed(l.diff)), React.createElement("td", {
    className: "r nowrap"
  }, side === "m" && React.createElement("button", {
    className: "link-btn",
    title: s.fixHint,
    onClick: () => onAct({
      action: "fix",
      take: take.id,
      id: l.id
    })
  }, s.fix), " ", React.createElement("button", {
    className: "btn-outline",
    onClick: () => onAct({
      action: "confirm",
      take: take.id,
      side,
      ids: [l.id]
    })
  }, s.confirm))))))));
}
function MyHistory({
  t,
  ov,
  onAct
}) {
  const s = t.stock.my;
  const archived = ov.takes.flatMap(tk => tk.lines.filter(l => l.done).map(l => ({
    ...l,
    take: tk
  }))).sort((a, b) => b.done.localeCompare(a.done));
  const del = (tk, i) => {
    if (i !== 0) return;
    if (confirm(tk.first ? s.deleteFirst : s.deleteOne(dmy(tk.day)))) onAct({
      action: "delete",
      take: tk.id
    });
  };
  return React.createElement("div", {
    className: "my-history"
  }, React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "strong my-title"
  }, s.hist.takes), ov.takes.length ? React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, s.col.date), React.createElement("th", null, s.col.file), React.createElement("th", {
    className: "r"
  }, s.col.rows), React.createElement("th", {
    className: "r"
  }, s.missSyrve), React.createElement("th", {
    className: "r"
  }, s.missMy), React.createElement("th", null))), React.createElement("tbody", null, ov.takes.map((tk, i) => React.createElement("tr", {
    key: tk.id
  }, React.createElement("td", {
    className: "nowrap"
  }, dmy(tk.day), " · ", s.modes[tk.mode], tk.first && React.createElement("span", {
    className: "tag"
  }, s.startTag), React.createElement("div", {
    className: "muted small"
  }, s.importedAt, " ", stampStr(tk.at))), React.createElement("td", null, tk.hasFile ? React.createElement("a", {
    href: `/api/stock/my/file?take=${encodeURIComponent(tk.id)}`,
    download: tk.file || true,
    title: s.download
  }, "⬇ ", tk.file || s.download) : tk.file || "—", tk.miss.length > 0 && React.createElement("div", {
    className: "warn-text small",
    title: tk.miss.join(", ")
  }, s.missRows(tk.miss.length))), React.createElement("td", {
    className: "r mono"
  }, tk.count), React.createElement("td", {
    className: "r mono"
  }, tk.lines.filter(l => l.side === "s").length), React.createElement("td", {
    className: "r mono"
  }, tk.first ? "—" : tk.lines.filter(l => l.side === "m").length), React.createElement("td", {
    className: "r"
  }, i === 0 && React.createElement("button", {
    className: "link-btn red-text",
    onClick: () => del(tk, i)
  }, s.del))))))) : React.createElement(Empty, null, s.hist.noTakes)), React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "strong my-title"
  }, s.hist.archived), archived.length ? React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, s.col.product), React.createElement("th", null, s.col.take), React.createElement("th", {
    className: "r"
  }, s.col.counted), React.createElement("th", {
    className: "r"
  }, s.col.other), React.createElement("th", {
    className: "r"
  }, s.col.diff), React.createElement("th", null, s.col.confirmed))), React.createElement("tbody", null, archived.map(l => React.createElement("tr", {
    key: l.take.id + l.side + l.id
  }, React.createElement("td", {
    className: "strong"
  }, l.name), React.createElement("td", {
    className: "nowrap"
  }, dmy(l.take.day)), React.createElement("td", {
    className: "r mono nowrap"
  }, qtyStr(l.counted), " ", l.unit), React.createElement("td", {
    className: "r mono nowrap"
  }, l.side === "s" ? "Syrve" : "MyStorage", " ", qtyStr(l.other)), React.createElement("td", {
    className: "r mono nowrap"
  }, signed(l.diff)), React.createElement("td", {
    className: "nowrap muted"
  }, stampStr(l.done))))))) : React.createElement(Empty, null, s.hist.noArchived)), React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "strong my-title"
  }, s.hist.edits), ov.edits.length ? React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, s.col.date), React.createElement("th", null, s.col.product), React.createElement("th", {
    className: "r"
  }, s.col.was), React.createElement("th", {
    className: "r"
  }, s.col.now), React.createElement("th", {
    className: "r"
  }, s.col.change), React.createElement("th", null))), React.createElement("tbody", null, ov.edits.map((e, i) => React.createElement("tr", {
    key: i
  }, React.createElement("td", {
    className: "nowrap mono"
  }, stampStr(e.at)), React.createElement("td", {
    className: "strong"
  }, e.name), React.createElement("td", {
    className: "r mono nowrap"
  }, e.from === null ? "—" : qtyStr(e.from) + " " + e.unit), React.createElement("td", {
    className: "r mono nowrap"
  }, qtyStr(e.to), " ", e.unit), React.createElement("td", {
    className: "r mono nowrap"
  }, signed(e.delta)), React.createElement("td", {
    className: "muted small"
  }, e.note && e.note.startsWith("= ") ? s.fromTake(dmy(e.note.slice(2))) : e.note)))))) : React.createElement(Empty, null, s.hist.noEdits)));
}
const pctChange = (a, b) => a && b ? Math.round((a / b - 1) * 1000) / 10 : null;
function Change({
  v
}) {
  if (v === null || v === undefined) return React.createElement("span", {
    className: "muted"
  }, "—");
  if (!v) return React.createElement("span", {
    className: "muted"
  }, "0%");
  return React.createElement("span", {
    className: v > 0 ? "red-text" : "s-ok"
  }, v > 0 ? "▲ +" : "▼ ", v, "%");
}
function PeriodBar({
  t,
  today,
  range,
  setRange
}) {
  const s = t.stock.my.tg;
  const [from, to] = range;
  const len = Math.round((Date.parse(to) - Date.parse(from)) / 86400000) + 1;
  const cur = to === today ? {
    7: "week",
    30: "month",
    365: "year"
  }[len] : null;
  return React.createElement("div", {
    className: "toolbar my-range my-period"
  }, React.createElement("div", {
    className: "segmented"
  }, [["week", 7], ["month", 30], ["year", 365]].map(([k, d]) => React.createElement("button", {
    key: k,
    className: cur === k ? "on" : "",
    onClick: () => setRange([shiftDay(today, -(d - 1)), today])
  }, s.periods[k]))), React.createElement("input", {
    type: "date",
    className: "input",
    max: to,
    value: from,
    onChange: e => e.target.value && setRange([e.target.value, to])
  }), React.createElement("span", {
    className: "muted"
  }, "—"), React.createElement("input", {
    type: "date",
    className: "input",
    min: from,
    max: today,
    value: to,
    onChange: e => e.target.value && setRange([from, e.target.value])
  }), React.createElement("span", {
    className: "muted small"
  }, s.prevNote));
}
function useMyTg(t, guard, today, reload) {
  const [range, setRange] = useState(() => [shiftDay(today, -29), today]);
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const tries = useRef(0);
  const url = `/api/stock/my/tg?from=${range[0]}&to=${range[1]}`;
  const load = useCallback(async () => {
    try {
      setD(await guard(() => api(url)));
      setErr("");
    } catch (e) {
      setErr(e.message);
    }
  }, [guard, url]);
  useEffect(() => {
    tries.current = 0;
    load();
  }, [load]);
  useEffect(() => {
    if (!d || !d.pending || tries.current >= 8) return;
    const id = setTimeout(() => {
      tries.current++;
      load();
    }, 1500);
    return () => clearTimeout(id);
  }, [d, load]);
  const act = async body => {
    try {
      setD(await guard(() => api(url, body)));
      setErr("");
      reload();
    } catch (e) {
      setErr(t.stock.my.errors[e.message] || e.message);
    }
  };
  return {
    range,
    setRange,
    d,
    err,
    act
  };
}
function TgUnlinked({
  t,
  list,
  items,
  onAct
}) {
  const s = t.stock.my.tg;
  if (!list.length) return null;
  return React.createElement("div", {
    className: "card my-miss my-unlinked"
  }, React.createElement("div", {
    className: "my-miss-head"
  }, React.createElement("div", null, React.createElement("b", null, s.unlinkedTitle), " ", React.createElement("span", {
    className: "muted small"
  }, "· ", list.length))), React.createElement("div", {
    className: "muted small my-sub0"
  }, s.unlinkedNote), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, t.stock.my.col.date), React.createElement("th", null, s.col.kind), React.createElement("th", null, s.col.written), React.createElement("th", null, s.col.link), React.createElement("th", null))), React.createElement("tbody", null, list.map(e => React.createElement("tr", {
    key: e.kind + e.id
  }, React.createElement("td", {
    className: "nowrap mono"
  }, stampStr(e.at)), React.createElement("td", {
    className: "nowrap"
  }, s.kinds[e.kind]), React.createElement("td", null, e.name, " ", React.createElement("span", {
    className: "mono"
  }, e.rawQty === null ? "" : qtyStr(e.rawQty), " ", e.rawUnit), e.total ? React.createElement("span", {
    className: "muted"
  }, " · ", qtyStr(e.total), " ₾") : null, e.item && e.qty === null && React.createElement("div", {
    className: "warn-text small"
  }, s.noUnit)), React.createElement("td", null, React.createElement("select", {
    className: "input link-select",
    value: e.item || "",
    onChange: x => x.target.value && onAct({
      action: "link",
      kind: e.kind,
      id: e.id,
      item: x.target.value
    })
  }, React.createElement("option", {
    value: ""
  }, "—"), [...items].sort((a, b) => (e.kind === "cook" ? b.semi - a.semi : a.semi - b.semi) || a.name.localeCompare(b.name)).map(it => React.createElement("option", {
    key: it.id,
    value: it.id
  }, it.name, " (", it.unit, ")")))), React.createElement("td", {
    className: "r"
  }, React.createElement("button", {
    className: "link-btn red-text",
    onClick: () => confirm(s.deleteOne) && onAct({
      action: "delete",
      kind: e.kind,
      id: e.id
    })
  }, s.del))))))));
}
function BuysView({
  t,
  guard,
  today,
  reload
}) {
  const s = t.stock.my.tg;
  const {
    range,
    setRange,
    d,
    err,
    act
  } = useMyTg(t, guard, today, reload);
  const [open, setOpen] = useState("");
  const [q, setQ] = useState("");
  const bar = React.createElement(PeriodBar, {
    t: t,
    today: today,
    range: range,
    setRange: setRange
  });
  if (!d) return React.createElement(React.Fragment, null, bar, React.createElement("div", {
    className: "card"
  }, err ? React.createElement("div", {
    className: "empty error-text"
  }, err) : React.createElement(Empty, null, t.loading)));
  const day = e => e.at.slice(0, 10);
  const ok = e => e.item && e.qty;
  const cur = d.buys.filter(e => ok(e) && day(e) >= d.from),
    prev = d.buys.filter(e => ok(e) && day(e) <= d.prevTo);
  const group = list => {
    const g = new Map();
    for (const e of list) {
      const x = g.get(e.item) || {
        id: e.item,
        name: e.itemName,
        unit: e.unit,
        qty: 0,
        total: 0,
        pq: 0,
        n: 0
      };
      x.qty += e.qty;
      x.n++;
      if (e.total) {
        x.total += e.total;
        x.pq += e.qty;
      }
      g.set(e.item, x);
    }
    return g;
  };
  const gc = group(cur),
    gp = group(prev);
  const qn = norm(q);
  const rows = [...gc.values()].map(x => ({
    ...x,
    avg: x.pq ? x.total / x.pq : null,
    prev: gp.get(x.id)?.pq ? gp.get(x.id).total / gp.get(x.id).pq : null
  })).filter(x => !qn || norm(x.name).includes(qn)).sort((a, b) => b.total - a.total || a.name.localeCompare(b.name));
  const sum = list => list.reduce((a, e) => a + (e.total || 0), 0);
  const total = sum(cur),
    totalPrev = sum(prev);
  return React.createElement(React.Fragment, null, bar, React.createElement("div", {
    className: "kpis"
  }, React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.buys), React.createElement("div", {
    className: "kpi-value"
  }, cur.length)), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.spent), React.createElement("div", {
    className: "kpi-value"
  }, money(total)), React.createElement("div", {
    className: "small"
  }, s.kpi.vsPrev, " ", React.createElement(Change, {
    v: pctChange(total, totalPrev)
  }))), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.products), React.createElement("div", {
    className: "kpi-value"
  }, rows.length))), err && React.createElement("div", {
    className: "card notice error-text"
  }, err), React.createElement(TgUnlinked, {
    t: t,
    list: d.unlinked,
    items: d.items,
    onAct: act
  }), React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "toolbar inner"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.stock.search,
    value: q,
    onChange: e => setQ(e.target.value)
  })), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table stock-table my-tg-table"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, t.stock.col.name), React.createElement("th", {
    className: "r"
  }, s.col.bought), React.createElement("th", {
    className: "r"
  }, s.col.spent), React.createElement("th", {
    className: "r"
  }, s.col.avg), React.createElement("th", {
    className: "r"
  }, s.col.prev), React.createElement("th", {
    className: "r"
  }, s.col.change))), React.createElement("tbody", null, rows.flatMap(x => {
    const isOpen = open === x.id;
    return [React.createElement("tr", {
      key: x.id,
      className: isOpen ? "row-open" : ""
    }, React.createElement("td", null, React.createElement("button", {
      className: "name-btn strong",
      onClick: () => setOpen(isOpen ? "" : x.id)
    }, React.createElement("span", {
      className: "caret"
    }, isOpen ? "▾" : "▸"), x.name), React.createElement("span", {
      className: "muted small"
    }, " · ", x.n, "×")), React.createElement("td", {
      className: "r mono nowrap"
    }, qtyStr(x.qty), " ", x.unit), React.createElement("td", {
      className: "r mono nowrap"
    }, x.total ? x.total.toFixed(2) + " ₾" : "—"), React.createElement("td", {
      className: "r mono nowrap strong"
    }, x.avg === null ? "—" : x.avg.toFixed(2) + " ₾/" + x.unit), React.createElement("td", {
      className: "r mono nowrap muted"
    }, x.prev === null ? "—" : x.prev.toFixed(2) + " ₾"), React.createElement("td", {
      className: "r nowrap"
    }, React.createElement(Change, {
      v: pctChange(x.avg, x.prev)
    }))), isOpen && React.createElement("tr", {
      key: x.id + ":l",
      className: "sub"
    }, React.createElement("td", {
      colSpan: 6
    }, React.createElement("div", {
      className: "rs-detail"
    }, React.createElement("div", {
      className: "table-scroll"
    }, React.createElement("table", {
      className: "table mini"
    }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, t.stock.my.col.date), React.createElement("th", null, s.col.by), React.createElement("th", null, s.col.written), React.createElement("th", {
      className: "r"
    }, s.col.bought), React.createElement("th", {
      className: "r"
    }, s.col.spent), React.createElement("th", {
      className: "r"
    }, s.col.unitPrice), React.createElement("th", null))), React.createElement("tbody", null, d.buys.filter(e => e.item === x.id && day(e) >= d.from).sort((a, b) => b.at.localeCompare(a.at)).map(e => React.createElement("tr", {
      key: e.id
    }, React.createElement("td", {
      className: "nowrap mono"
    }, stampStr(e.at)), React.createElement("td", null, e.by), React.createElement("td", null, e.name, " ", React.createElement("span", {
      className: "muted mono"
    }, e.rawQty === null ? "" : qtyStr(e.rawQty), " ", e.rawUnit)), React.createElement("td", {
      className: "r mono nowrap"
    }, qtyStr(e.qty), " ", x.unit), React.createElement("td", {
      className: "r mono nowrap"
    }, e.total ? qtyStr(e.total) + " ₾" : "—"), React.createElement("td", {
      className: "r mono nowrap"
    }, e.unitPrice === null ? "—" : e.unitPrice.toFixed(2) + " ₾"), React.createElement("td", {
      className: "r"
    }, React.createElement("button", {
      className: "link-btn red-text",
      onClick: () => confirm(s.deleteOne) && act({
        action: "delete",
        kind: "buy",
        id: e.id
      })
    }, s.del))))))))))];
  })))), !rows.length && React.createElement(Empty, null, s.noBuys), React.createElement("div", {
    className: "muted small table-foot"
  }, s.buysNote)));
}
function CooksView({
  t,
  guard,
  today,
  reload
}) {
  const s = t.stock.my.tg;
  const {
    range,
    setRange,
    d,
    err,
    act
  } = useMyTg(t, guard, today, reload);
  const [open, setOpen] = useState("");
  const [q, setQ] = useState("");
  const bar = React.createElement(PeriodBar, {
    t: t,
    today: today,
    range: range,
    setRange: setRange
  });
  if (!d) return React.createElement(React.Fragment, null, bar, React.createElement("div", {
    className: "card"
  }, err ? React.createElement("div", {
    className: "empty error-text"
  }, err) : React.createElement(Empty, null, t.loading)));
  const day = e => e.at.slice(0, 10);
  const ok = e => e.item && e.qty;
  const cur = d.cooks.filter(e => ok(e) && day(e) >= d.from),
    prev = d.cooks.filter(e => ok(e) && day(e) <= d.prevTo);
  const perUnit = list => {
    const c = list.filter(e => e.cost !== null && !e.partial);
    const qq = c.reduce((a, e) => a + e.qty, 0);
    return qq ? c.reduce((a, e) => a + e.cost, 0) / qq : null;
  };
  const qn = norm(q);
  const rows = d.items.filter(it => it.semi && (!qn || norm(it.name).includes(qn))).map(it => {
    const mine = cur.filter(e => e.item === it.id);
    return {
      ...it,
      batches: mine,
      qty: mine.reduce((a, e) => a + e.qty, 0),
      avg: perUnit(mine),
      prev: perUnit(prev.filter(e => e.item === it.id)),
      last: d.cooks.find(e => e.item === it.id) || null,
      shelf: d.shelf[it.id]
    };
  }).sort((a, b) => b.batches.length - a.batches.length || a.name.localeCompare(b.name));
  const src = s.src;
  return React.createElement(React.Fragment, null, bar, React.createElement("div", {
    className: "kpis"
  }, React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.batches), React.createElement("div", {
    className: "kpi-value"
  }, cur.length)), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.cookCost), React.createElement("div", {
    className: "kpi-value"
  }, money(cur.reduce((a, e) => a + (e.cost || 0), 0)))), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.semis), React.createElement("div", {
    className: "kpi-value"
  }, rows.filter(r => r.batches.length).length, " / ", rows.length))), err && React.createElement("div", {
    className: "card notice error-text"
  }, err), d.pending > 0 && React.createElement("div", {
    className: "card notice muted small"
  }, s.pending(d.pending)), d.costError && React.createElement("div", {
    className: "card notice muted small"
  }, s.costError, d.costError), React.createElement(TgUnlinked, {
    t: t,
    list: d.unlinked,
    items: d.items,
    onAct: act
  }), React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "toolbar inner"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.stock.search,
    value: q,
    onChange: e => setQ(e.target.value)
  })), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table stock-table my-tg-table"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, t.stock.col.name), React.createElement("th", {
    className: "r"
  }, s.col.cooked), React.createElement("th", {
    className: "r"
  }, s.col.costUnit), React.createElement("th", {
    className: "r"
  }, s.col.prev), React.createElement("th", {
    className: "r"
  }, s.col.change), React.createElement("th", {
    className: "r",
    title: s.shelfHint
  }, s.col.shelf), React.createElement("th", null, s.col.lastBatch))), React.createElement("tbody", null, rows.flatMap(x => {
    const isOpen = open === x.id;
    return [React.createElement("tr", {
      key: x.id,
      className: (isOpen ? "row-open" : "") + (x.batches.length ? "" : " my-off")
    }, React.createElement("td", null, React.createElement("button", {
      className: "name-btn strong",
      onClick: () => setOpen(isOpen ? "" : x.id)
    }, React.createElement("span", {
      className: "caret"
    }, isOpen ? "▾" : "▸"), x.name), x.batches.length > 0 && React.createElement("span", {
      className: "muted small"
    }, " · ", x.batches.length, "×")), React.createElement("td", {
      className: "r mono nowrap"
    }, x.qty ? qtyStr(x.qty) + " " + x.unit : "—"), React.createElement("td", {
      className: "r mono nowrap strong"
    }, x.avg === null ? "—" : x.avg.toFixed(2) + " ₾/" + x.unit), React.createElement("td", {
      className: "r mono nowrap muted"
    }, x.prev === null ? "—" : x.prev.toFixed(2) + " ₾"), React.createElement("td", {
      className: "r nowrap"
    }, React.createElement(Change, {
      v: pctChange(x.avg, x.prev)
    })), React.createElement("td", {
      className: "r nowrap"
    }, React.createElement(NumInput, {
      value: x.shelf ?? null,
      placeholder: "—",
      title: s.shelfHint,
      onSave: days => act({
        action: "shelf",
        item: x.id,
        days
      })
    }), React.createElement("span", {
      className: "unit-label"
    }, s.days)), React.createElement("td", {
      className: "nowrap small"
    }, x.last ? React.createElement(React.Fragment, null, dmy(x.last.at), x.last.exp && React.createElement("span", {
      className: "muted"
    }, " · ", s.exp, " ", dmy(x.last.exp))) : React.createElement("span", {
      className: "muted"
    }, "—"))), isOpen && React.createElement("tr", {
      key: x.id + ":b",
      className: "sub"
    }, React.createElement("td", {
      colSpan: 7
    }, React.createElement("div", {
      className: "rs-detail"
    }, !x.batches.length && React.createElement("div", {
      className: "muted small"
    }, s.noBatches), x.batches.map(b => React.createElement("div", {
      key: b.id,
      className: "my-batch"
    }, React.createElement("div", {
      className: "my-batch-head"
    }, React.createElement("b", null, stampStr(b.at)), " · ", b.by, " · ", React.createElement("span", {
      className: "mono"
    }, qtyStr(b.qty), " ", x.unit), b.exp && React.createElement("span", {
      className: "tag"
    }, s.exp, " ", dmy(b.exp)), React.createElement("span", {
      className: "mono"
    }, " · ", b.cost === null ? "—" : (b.partial ? "≥ " : "") + b.cost.toFixed(2) + " ₾", b.perUnit !== null && !b.partial && React.createElement("span", {
      className: "muted"
    }, " (", b.perUnit.toFixed(2), " ₾/", x.unit, ")")), React.createElement("button", {
      className: "link-btn red-text",
      onClick: () => confirm(s.deleteOne) && act({
        action: "delete",
        kind: "cook",
        id: b.id
      })
    }, s.del)), b.lines.length ? React.createElement("table", {
      className: "table mini"
    }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, s.col.ingredient), React.createElement("th", {
      className: "r"
    }, s.col.used), React.createElement("th", {
      className: "r"
    }, s.col.unitPrice), React.createElement("th", {
      className: "r"
    }, s.col.cost), React.createElement("th", null, s.col.priceFrom))), React.createElement("tbody", null, b.lines.map(l => React.createElement("tr", {
      key: l.id
    }, React.createElement("td", null, l.name), React.createElement("td", {
      className: "r mono nowrap"
    }, qtyStr(l.qty), " ", l.unit), React.createElement("td", {
      className: "r mono nowrap"
    }, l.price === null ? "—" : l.price.toFixed(2) + " ₾"), React.createElement("td", {
      className: "r mono nowrap"
    }, l.cost === null ? "—" : l.cost.toFixed(2) + " ₾"), React.createElement("td", {
      className: "muted small"
    }, l.src ? src[l.src] : s.noPrice))))) : React.createElement("div", {
      className: "muted small"
    }, s.noRecipe))))))];
  })))), React.createElement("div", {
    className: "muted small table-foot"
  }, s.cooksNote)));
}
// the inner view of Storage the assistant wants open: compare, syrve, my (stock), buys, cooks
let storageAt = "";
const STORAGE_PARTS = ["buys", "cooks"];
function useStorageAt(take) {
  useEffect(() => {
    take();
    addEventListener("storage-view", take);
    return () => removeEventListener("storage-view", take);
  }, []);
}
function MyTab({
  t,
  guard,
  data,
  save,
  reload
}) {
  const s = t.stock.my;
  const [ov, setOv] = useState(null);
  const [err, setErr] = useState("");
  const [q, setQ] = useState("");
  const [only, setOnly] = useState("");
  const [open, setOpen] = useState("");
  const [importing, setImporting] = useState(false);
  useEffect(() => {
    const close = () => setImporting(false);
    addEventListener("close-windows", close);
    return () => removeEventListener("close-windows", close);
  }, []);
  const [sub, setSub] = useState("");
  const [xlBusy, setXlBusy] = useState(false);
  const [part, setPart] = useState("stock");
  useStorageAt(() => {
    if (storageAt !== "my" && !STORAGE_PARTS.includes(storageAt)) return;
    setPart(storageAt === "my" ? "stock" : storageAt);
    storageAt = "";
  });
  const loadOv = useCallback(async () => {
    try {
      setOv(await guard(() => api("/api/stock/my")));
      setErr("");
    } catch (e) {
      setErr(e.message);
    }
  }, [guard]);
  useEffect(() => {
    loadOv();
  }, [loadOv]);
  const act = async body => {
    try {
      setOv(await guard(() => api("/api/stock/my", body)));
      setErr("");
      reload();
    } catch (e) {
      setErr(s.errors[e.message] || e.message);
    }
  };
  const xl = async () => {
    setXlBusy(true);
    try {
      await exportStocktake(t, data.items, data.today);
      setErr("");
    } catch (e) {
      setErr(s.errors[e.message] || e.message);
    }
    setXlBusy(false);
  };
  const t0 = data.my?.t0 || "";
  const today = data.today;
  const partSwitch = React.createElement("div", {
    className: "segmented my-parts"
  }, ["stock", "buys", "cooks"].map(k => React.createElement("button", {
    key: k,
    className: part === k ? "on" : "",
    onClick: () => setPart(k)
  }, s.subs[k])));
  if (part === "buys") return React.createElement(React.Fragment, null, partSwitch, React.createElement(BuysView, {
    t: t,
    guard: guard,
    today: today,
    reload: reload
  }));
  if (part === "cooks") return React.createElement(React.Fragment, null, partSwitch, React.createElement(CooksView, {
    t: t,
    guard: guard,
    today: today,
    reload: reload
  }));
  const qn = norm(q);
  const rows = data.items.filter(it => !qn || norm(it.name).includes(qn) || norm(it.group).includes(qn)).filter(it => !only || (only === "counted" ? it.my !== null : it.my === null)).sort((a, b) => (a.my === null) - (b.my === null) || a.name.localeCompare(b.name));
  const open1 = ov ? ov.takes.flatMap(tk => ["s", "m"].map(side => ({
    tk,
    side,
    lines: tk.lines.filter(l => l.side === side && !l.done)
  }))).filter(b => b.lines.length) : [];
  return React.createElement(React.Fragment, null, partSwitch, React.createElement("div", {
    className: "kpis"
  }, React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.start), React.createElement("div", {
    className: "kpi-value"
  }, t0 ? dmy(t0) : "—"), React.createElement("div", {
    className: "muted small"
  }, t0 ? s.kpi.startNote : s.kpi.notStarted)), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.counted), React.createElement("div", {
    className: "kpi-value"
  }, data.my?.tracked ?? 0, " / ", data.items.length)), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.lastTake), React.createElement("div", {
    className: "kpi-value"
  }, ov?.takes[0] ? dmy(ov.takes[0].day) : "—"), ov?.takes[0] && React.createElement("div", {
    className: "muted small"
  }, s.modes[ov.takes[0].mode])), React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, s.kpi.unlinked), React.createElement("div", {
    className: "kpi-value" + (data.my?.unmatched ? " warn-text" : "")
  }, data.my?.unmatched ?? 0), data.my?.unmatched > 0 && React.createElement("button", {
    className: "link-btn small",
    onClick: () => setSub(sub === "unlinked" ? "" : "unlinked")
  }, s.show))), !t0 && React.createElement("div", {
    className: "card notice"
  }, React.createElement("b", null, s.startTitle), React.createElement("ol", {
    className: "my-steps"
  }, s.startSteps.map((x, i) => React.createElement("li", {
    key: i
  }, x)))), data.my?.error && React.createElement("div", {
    className: "card notice error-text small"
  }, s.syrveError, data.my.error, ". ", s.incomplete), data.my?.unlinkedTg > 0 && React.createElement("div", {
    className: "card notice warn-text"
  }, s.unlinkedTg(data.my.unlinkedTg)), err && React.createElement("div", {
    className: "card notice error-text"
  }, err), open1.map(b => React.createElement(MissBlock, {
    key: b.tk.id + b.side,
    t: t,
    take: b.tk,
    side: b.side,
    lines: b.lines,
    onAct: act
  })), sub === "unlinked" && ov && React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "strong my-title"
  }, s.unlinkedTitle), React.createElement("div", {
    className: "muted small my-sub"
  }, s.unlinkedNote), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table mini"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, s.col.date), React.createElement("th", null, s.col.waybill), React.createElement("th", null, s.col.seller), React.createElement("th", null, s.col.rsName), React.createElement("th", {
    className: "r"
  }, s.col.qty))), React.createElement("tbody", null, ov.unmatched.map((l, i) => React.createElement("tr", {
    key: i
  }, React.createElement("td", {
    className: "nowrap mono"
  }, stampStr(l.at)), React.createElement("td", {
    className: "mono"
  }, l.n), React.createElement("td", null, l.seller), React.createElement("td", null, l.name, l.code && React.createElement("span", {
    className: "muted small"
  }, " · ", l.code)), React.createElement("td", {
    className: "r mono nowrap"
  }, qtyStr(l.qty), " ", l.unit))))))), React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "toolbar inner"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.stock.search,
    value: q,
    onChange: e => setQ(e.target.value)
  }), React.createElement("select", {
    className: "input",
    value: only,
    onChange: e => setOnly(e.target.value)
  }, React.createElement("option", {
    value: ""
  }, t.stock.all), React.createElement("option", {
    value: "counted"
  }, s.onlyCounted), React.createElement("option", {
    value: "not"
  }, s.onlyNot)), React.createElement("button", {
    className: "btn-outline",
    disabled: xlBusy,
    "data-assist": "pricecheck.storage.excel",
    onClick: xl
  }, "⬇ ", s.export), React.createElement("button", {
    className: "btn-dark",
    "data-assist": "pricecheck.storage.stocktake",
    onClick: () => setImporting(true)
  }, "⬆ ", s.import), React.createElement("button", {
    className: "btn-outline" + (sub === "history" ? " on" : ""),
    "data-assist": "pricecheck.storage.history",
    onClick: () => setSub(sub === "history" ? "" : "history")
  }, s.history)), sub === "history" && ov && React.createElement("div", {
    className: "my-hist-wrap"
  }, React.createElement(MyHistory, {
    t: t,
    ov: ov,
    onAct: act
  })), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table stock-table my-table"
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, t.stock.col.name), React.createElement("th", {
    className: "r"
  }, s.parts.base), React.createElement("th", {
    className: "r"
  }, s.parts.in), React.createElement("th", {
    className: "r"
  }, s.parts.buy), React.createElement("th", {
    className: "r"
  }, s.parts.cook), React.createElement("th", {
    className: "r"
  }, s.parts.sale), React.createElement("th", {
    className: "r"
  }, s.parts.wo), React.createElement("th", {
    className: "r"
  }, s.parts.edit), React.createElement("th", {
    className: "r"
  }, "MyStorage"), React.createElement("th", null, s.col.exp), React.createElement("th", null, s.col.lastIn))), React.createElement("tbody", null, rows.slice(0, MAX_STOCK_ROWS).flatMap(it => {
    const p = it.myParts,
      isOpen = open === it.id,
      u = it.unit;
    const cell = (v, sign) => p ? React.createElement("span", {
      className: "mono"
    }, sign === "-" ? v ? "−" + qtyStr(v) : "0" : sign === "+" ? v ? "+" + qtyStr(v) : "0" : sign === "±" ? signed(v) : v === null ? "—" : qtyStr(v)) : React.createElement("span", {
      className: "muted"
    }, "—");
    return [React.createElement("tr", {
      key: it.id,
      className: (isOpen ? "row-open" : "") + (p ? "" : " my-off")
    }, React.createElement("td", null, React.createElement("button", {
      className: "name-btn strong",
      "aria-expanded": isOpen,
      onClick: () => setOpen(isOpen ? "" : it.id)
    }, React.createElement("span", {
      className: "caret"
    }, isOpen ? "▾" : "▸"), it.name), it.group && React.createElement("span", {
      className: "tag"
    }, it.group)), React.createElement("td", {
      className: "r nowrap"
    }, cell(p?.base)), React.createElement("td", {
      className: "r nowrap"
    }, cell(p?.in, "+"), p?.warn > 0 && React.createElement("span", {
      className: "red-text",
      title: s.warn(p.warn)
    }, " ⚠")), React.createElement("td", {
      className: "r nowrap"
    }, cell(p?.buy, "+")), React.createElement("td", {
      className: "r nowrap"
    }, cell(p?.cook, "±")), React.createElement("td", {
      className: "r nowrap"
    }, cell(p?.sale, "-")), React.createElement("td", {
      className: "r nowrap"
    }, cell(p?.wo, "-")), React.createElement("td", {
      className: "r nowrap"
    }, cell(p?.edit, "±")), React.createElement("td", {
      className: "r mono nowrap strong"
    }, it.my === null ? React.createElement("span", {
      className: "muted"
    }, "—") : React.createElement("span", {
      className: it.my < 0 ? "red-text" : ""
    }, qtyStr(it.my), " ", u)), React.createElement("td", {
      className: "nowrap small" + (p?.exp && p.exp <= today ? " red-text" : "")
    }, p?.exp ? dmy(p.exp) : React.createElement("span", {
      className: "muted"
    }, "—")), React.createElement("td", {
      className: "nowrap small"
    }, p?.lastIn ? React.createElement(React.Fragment, null, dmy(p.lastIn.at), " ", React.createElement("span", {
      className: "muted"
    }, "+", qtyStr(p.lastIn.amt), " ", u)) : React.createElement("span", {
      className: "muted"
    }, "—"))), isOpen && React.createElement("tr", {
      key: it.id + ":my",
      className: "sub"
    }, React.createElement("td", {
      colSpan: 11
    }, React.createElement(MyItemDetail, {
      t: t,
      guard: guard,
      item: it,
      t0: t0,
      today: today,
      products: data.products,
      onSaveProds: prods => save({
        id: it.id,
        prods
      })
    })))];
  })))), !rows.length && React.createElement(Empty, null, t.stock.empty), rows.length > MAX_STOCK_ROWS && React.createElement("div", {
    className: "muted small table-foot"
  }, t.stock.showing(MAX_STOCK_ROWS, rows.length)), React.createElement("div", {
    className: "muted small table-foot"
  }, s.note)), importing && React.createElement(ImportModal, {
    t: t,
    guard: guard,
    today: today,
    started: !!t0,
    onClose: () => setImporting(false),
    onDone: r => {
      setOv(r);
      setImporting(false);
      setSub("");
      reload();
    }
  }));
}
function StorageTab({
  t,
  guard
}) {
  const [view, setView] = useState("compare");
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [day, setDay] = useState("");
  const [open, setOpen] = useState("");
  const seq = useRef(0);
  const load = useCallback(async fresh => {
    const n = ++seq.current;
    setBusy(true);
    const qs = new URLSearchParams();
    if (day) qs.set("date", day);
    if (fresh) qs.set("fresh", "1");
    try {
      const r = await guard(() => api("/api/stock" + (qs.toString() ? "?" + qs : "")));
      if (n === seq.current) {
        setData(r);
        setErr("");
      }
    } catch (e) {
      if (n === seq.current) setErr(e.message);
    }
    if (n === seq.current) setBusy(false);
  }, [guard, day]);
  useEffect(() => {
    load(false);
    if (day) return;
    const id = setInterval(() => {
      if (document.visibilityState === "visible") load(false);
    }, 60000);
    return () => clearInterval(id);
  }, [load, day]);
  const save = async body => {
    try {
      const r = await guard(() => api("/api/stock", body));
      if (day) await load(false);else {
        seq.current++;
        setData(r);
        setErr("");
        setBusy(false);
      }
    } catch (e) {
      setErr(t.stock.my.errors[e.message] || e.message);
    }
  };
  const pickView = v => {
    setView(v);
    setOpen("");
    setFilter("");
    if (v !== "syrve") setDay("");
  };
  useStorageAt(() => {
    if (!storageAt) return;
    const mine = storageAt === "my" || STORAGE_PARTS.includes(storageAt);
    pickView(mine ? "my" : storageAt);
    if (!mine) storageAt = ""; // MyTab takes the rest
  });
  const switcher = React.createElement("div", {
    className: "segmented view-switch"
  }, ["compare", "syrve", "my"].map(v => React.createElement("button", {
    key: v,
    className: view === v ? "on" : "",
    onClick: () => pickView(v)
  }, t.stock.views[v])));
  if (!data || view !== "syrve" && data.live === false) {
    return React.createElement(React.Fragment, null, switcher, React.createElement("div", {
      className: "card"
    }, err ? React.createElement("div", {
      className: "empty error-text"
    }, t.stock.error, err) : React.createElement(Empty, null, t.loading)));
  }
  if (view === "my") return React.createElement(React.Fragment, null, switcher, React.createElement(MyTab, {
    t: t,
    guard: guard,
    data: data,
    save: save,
    reload: () => load(false)
  }));
  const live = data.live !== false;
  const today = data.today || new Date().toISOString().slice(0, 10);
  const yesterday = shiftDay(today, -1);
  const pickDay = v => setDay(!v || v >= today ? "" : v);
  const compare = view === "compare";
  const started = !!data.my?.t0;
  const same = it => it.my === null ? null : isZero(it.my - it.syrveAll);
  const f = !live && (filter === "low" || filter === "min") ? "" : filter;
  const qn = norm(q);
  const rows = data.items.filter(it => !qn || norm(it.name).includes(qn) || norm(it.group).includes(qn) || norm(it.link?.name).includes(qn)).filter(it => !f || (f === "low" ? isLow(it) : f === "min" ? it.min !== null : f === "diff" ? same(it) === false : f === "same" ? same(it) === true : it.prio === f)).sort((a, b) => isLow(b) - isLow(a) || (PRIO_RANK[a.prio] ?? 3) - (PRIO_RANK[b.prio] ?? 3) || a.name.localeCompare(b.name));
  const lowCount = data.items.filter(isLow).length;
  const sameCount = data.items.filter(it => same(it) === true).length,
    diffCount = data.items.filter(it => same(it) === false).length;
  const inv = data.inventory;
  const cols = compare ? 8 : 4;
  return React.createElement(React.Fragment, null, switcher, !compare && React.createElement("div", {
    className: "toolbar stock-days"
  }, React.createElement("div", {
    className: "segmented"
  }, React.createElement("button", {
    className: !day ? "on" : "",
    onClick: () => setDay("")
  }, t.stock.today), React.createElement("button", {
    className: day === yesterday ? "on" : "",
    onClick: () => setDay(yesterday)
  }, t.stock.yesterday)), React.createElement("input", {
    type: "date",
    className: "input",
    title: t.stock.date,
    "aria-label": t.stock.date,
    max: today,
    value: day || today,
    onChange: e => pickDay(e.target.value)
  }), busy && React.createElement("span", {
    className: "muted small"
  }, t.loading)), React.createElement("div", {
    className: "kpis"
  }, React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, t.stock.kpi.products), React.createElement("div", {
    className: "kpi-value"
  }, data.items.length)), compare && React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, t.stock.kpi.low), React.createElement("div", {
    className: "kpi-value" + (lowCount ? " red-text" : "")
  }, lowCount)), compare && React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, t.stock.kpi.match), React.createElement("div", {
    className: "kpi-value"
  }, started ? React.createElement(React.Fragment, null, React.createElement("span", {
    className: "s-ok"
  }, "✓ ", sameCount), " · ", React.createElement("span", {
    className: diffCount ? "red-text" : ""
  }, "✗ ", diffCount)) : "—"), React.createElement("div", {
    className: "muted small"
  }, started ? t.stock.kpi.since(dmy(data.my.t0)) : t.stock.my.kpi.notStarted)), !compare && React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, t.stock.kpi.lastInv), React.createElement("div", {
    className: "kpi-value"
  }, inv ? fmtDate(inv.date, true).slice(0, 10) : "—"), React.createElement("div", {
    className: "muted small"
  }, inv ? t.stock.invDoc(inv.num, inv.count) : t.stock.noInv)), live ? React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, t.stock.kpi.asOf), React.createElement("div", {
    className: "kpi-value"
  }, fmtDate(data.asOf).slice(6))) : React.createElement("div", {
    className: "card kpi"
  }, React.createElement("div", {
    className: "kpi-label"
  }, t.stock.kpi.endOfDay), React.createElement("div", {
    className: "kpi-value"
  }, fmtDate(data.day + "T00:00", true).slice(0, 10)))), !live && React.createElement("div", {
    className: "card notice muted small"
  }, t.stock.pastNote), compare && !started && React.createElement("div", {
    className: "card notice"
  }, t.stock.notStarted, " ", React.createElement("button", {
    className: "link-btn",
    onClick: () => pickView("my")
  }, "MyStorage →")), err && React.createElement("div", {
    className: "card notice error-text"
  }, t.stock.error, err), compare && data.alarmProblem === "no_group" && React.createElement("div", {
    className: "card notice"
  }, t.stock.noGroup), !compare && data.inventoryError && React.createElement("div", {
    className: "card notice muted small"
  }, t.stock.invError, data.inventoryError), compare && data.my?.error && React.createElement("div", {
    className: "card notice error-text small"
  }, t.stock.my.syrveError, data.my.error, ". ", t.stock.my.incomplete), React.createElement("div", {
    className: "card table-card"
  }, React.createElement("div", {
    className: "toolbar inner"
  }, React.createElement("input", {
    className: "input grow",
    placeholder: t.stock.search,
    value: q,
    onChange: e => setQ(e.target.value)
  }), React.createElement("select", {
    className: "input",
    value: f,
    onChange: e => setFilter(e.target.value)
  }, React.createElement("option", {
    value: ""
  }, t.stock.all), compare && started && React.createElement("option", {
    value: "diff"
  }, t.stock.onlyDiff), compare && started && React.createElement("option", {
    value: "same"
  }, t.stock.onlySame), compare && React.createElement("option", {
    value: "low"
  }, t.stock.low), compare && React.createElement("option", {
    value: "min"
  }, t.stock.withMin), PRIORITIES.map(p => React.createElement("option", {
    key: p,
    value: p
  }, t.stock.prioNames[p]))), !compare && data.stores.length > 1 && React.createElement("select", {
    className: "input",
    value: data.store,
    onChange: e => save({
      store: e.target.value
    })
  }, React.createElement("option", {
    value: ""
  }, t.stock.allStores), data.stores.map(s => React.createElement("option", {
    key: s.id,
    value: s.id
  }, s.name))), React.createElement("button", {
    className: "btn-outline",
    disabled: busy,
    onClick: () => load(true)
  }, t.stock.refresh)), React.createElement("div", {
    className: "table-scroll"
  }, React.createElement("table", {
    className: "table stock-table" + (compare ? "" : " past")
  }, React.createElement("thead", null, React.createElement("tr", null, React.createElement("th", null, t.stock.col.prio), React.createElement("th", null, t.stock.col.name), React.createElement("th", {
    className: "r"
  }, t.stock.col.syrve), compare && React.createElement("th", {
    className: "r",
    title: t.stock.myHint
  }, "MyStorage"), compare && React.createElement("th", {
    className: "r",
    title: t.stock.diffHint
  }, t.stock.col.diff), compare && React.createElement("th", {
    title: t.stock.sameHint
  }, t.stock.col.same), compare && React.createElement("th", {
    className: "r",
    title: t.stock.minHint
  }, t.stock.col.min), !compare && React.createElement("th", {
    className: "r"
  }, t.stock.col.inv), compare && React.createElement("th", null, t.stock.col.status))), React.createElement("tbody", null, rows.slice(0, MAX_STOCK_ROWS).flatMap(it => {
    const low = compare && isLow(it);
    const isOpen = compare && open === it.id;
    const sm = same(it);
    return [React.createElement("tr", {
      key: it.id,
      className: (low ? "row-low" : "") + (isOpen ? " row-open" : "")
    }, React.createElement("td", null, React.createElement(PrioPicker, {
      t: t,
      value: it.prio,
      readOnly: !compare,
      onChange: prio => save({
        id: it.id,
        prio
      })
    })), React.createElement("td", null, compare ? React.createElement("button", {
      className: "name-btn strong",
      "aria-expanded": isOpen,
      title: t.stock.my.open,
      onClick: () => setOpen(isOpen ? "" : it.id)
    }, React.createElement("span", {
      className: "caret"
    }, isOpen ? "▾" : "▸"), it.name) : React.createElement("span", {
      className: "strong"
    }, it.name), it.group && React.createElement("span", {
      className: "tag"
    }, it.group), compare && React.createElement(StockLink, {
      t: t,
      item: it,
      products: data.products,
      onSave: link => save({
        id: it.id,
        link
      })
    })), React.createElement("td", {
      className: "r mono nowrap" + (compare ? " muted" : "")
    }, qtyStr(compare ? it.syrveAll : it.syrve), " ", it.unit), compare && React.createElement("td", {
      className: "r nowrap"
    }, started ? React.createElement(React.Fragment, null, React.createElement(NumInput, {
      value: it.my,
      placeholder: "—",
      title: t.stock.myHint,
      onSave: my => save({
        id: it.id,
        my
      })
    }), React.createElement("span", {
      className: "unit-label"
    }, it.unit), data.my?.error && it.my !== null && React.createElement("span", {
      className: "warn-text small",
      title: t.stock.my.incomplete
    }, " ", t.stock.my.incompleteTag)) : React.createElement("span", {
      className: "muted"
    }, "—")), compare && React.createElement("td", {
      className: "r mono nowrap"
    }, sm === null ? React.createElement("span", {
      className: "muted"
    }, "—") : React.createElement("span", {
      className: sm ? "s-ok" : "red-text"
    }, signed(it.my - it.syrveAll))), compare && React.createElement("td", {
      className: "nowrap"
    }, sm === null ? React.createElement("span", {
      className: "muted"
    }, "—") : sm ? React.createElement("span", {
      className: "pill same-yes"
    }, "✓ ", t.stock.sameYes) : React.createElement("span", {
      className: "pill same-no"
    }, "✗ ", t.stock.sameNo)), compare && React.createElement("td", {
      className: "r nowrap"
    }, React.createElement(NumInput, {
      value: it.min,
      placeholder: "—",
      title: t.stock.minHint,
      onSave: min => save({
        id: it.id,
        min
      })
    }), React.createElement("span", {
      className: "unit-label"
    }, it.unit)), !compare && React.createElement("td", {
      className: "r mono nowrap"
    }, it.inv === null ? React.createElement("span", {
      className: "muted"
    }, "—") : React.createElement("span", {
      className: it.inv < 0 ? "red-text" : ""
    }, it.inv > 0 ? "+" : "", qtyStr(it.inv))), compare && React.createElement("td", {
      className: "nowrap"
    }, it.alarm ? React.createElement("span", {
      className: "pill alarm-" + it.alarm
    }, t.stock.alarm[it.alarm]) : low ? React.createElement("span", {
      className: "pill alarm-low"
    }, t.stock.alarm.low) : null)), isOpen && React.createElement("tr", {
      key: it.id + ":my",
      className: "sub"
    }, React.createElement("td", {
      colSpan: cols
    }, React.createElement(MyItemDetail, {
      t: t,
      guard: guard,
      item: it,
      t0: data.my?.t0 || "",
      today: today,
      products: data.products,
      onSaveProds: prods => save({
        id: it.id,
        prods
      })
    })))];
  })))), !rows.length && React.createElement(Empty, null, t.stock.empty), rows.length > MAX_STOCK_ROWS && React.createElement("div", {
    className: "muted small table-foot"
  }, t.stock.showing(MAX_STOCK_ROWS, rows.length))));
}
function ProductModal({
  t,
  lang,
  draft,
  products,
  onSave,
  onDelete,
  onClose
}) {
  const [p, setP] = useState(draft);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const isNew = !draft.id;
  const set = k => e => setP(v => ({
    ...v,
    [k]: e.target.value
  }));
  const cats = [...new Set([...CATEGORIES, ...products.map(x => x.category).filter(Boolean)])];
  const sups = [...new Set(products.filter(x => x.type === p.type).map(x => x.supplier).filter(Boolean))].sort();
  const pickSupplier = e => {
    const name = e.target.value;
    const known = products.find(x => x.supplier === name && (x.phone || x.contactName));
    setP(v => ({
      ...v,
      supplier: name,
      contactName: v.contactName || known?.contactName || "",
      phone: v.phone || known?.phone || ""
    }));
  };
  const save = async () => {
    if (!String(p.name || "").trim()) {
      setErr(t.nameRequired);
      return;
    }
    setBusy(true);
    setErr("");
    try {
      await onSave({
        ...p,
        basePrice: num(String(p.basePrice).replace(",", ".")),
        netSize: num(String(p.netSize ?? "").replace(",", "."))
      });
    } catch (er) {
      setErr(er.message === "conflict" ? t.conflict : t.saveFailed);
      setBusy(false);
    }
  };
  const remove = async () => {
    if (!confirm(t.deleteConfirm(p.name))) return;
    setBusy(true);
    try {
      await onDelete(p);
    } catch (er) {
      setErr(er.message === "conflict" ? t.conflict : t.saveFailed);
      setBusy(false);
    }
  };
  const field = (k, label, props = {}) => React.createElement("label", {
    className: "field"
  }, React.createElement("span", {
    className: "field-label"
  }, label), React.createElement("input", {
    className: "input",
    value: p[k] ?? "",
    onChange: set(k),
    ...props
  }));
  return React.createElement("div", {
    className: "modal-back",
    onMouseDown: e => e.target === e.currentTarget && onClose()
  }, React.createElement("div", {
    className: "card modal"
  }, React.createElement("div", {
    className: "modal-head"
  }, React.createElement("div", {
    className: "strong big"
  }, isNew ? t.newProduct : t.editProduct), React.createElement("button", {
    className: "x-plain",
    onClick: onClose
  }, "×")), React.createElement("div", {
    className: "segmented"
  }, ["distributor", "bazaar"].map(ty => React.createElement("button", {
    key: ty,
    className: p.type === ty ? "on" : "",
    onClick: () => setP(v => ({
      ...v,
      type: ty
    }))
  }, ty === "bazaar" ? t.typeBazaar : t.typeDistributor))), React.createElement("div", {
    className: "form-grid"
  }, React.createElement("label", {
    className: "field"
  }, React.createElement("span", {
    className: "field-label"
  }, t.f.category), React.createElement("input", {
    className: "input",
    list: "cat-list",
    value: p.category ?? "",
    onChange: set("category")
  }), React.createElement("datalist", {
    id: "cat-list"
  }, cats.map(c => React.createElement("option", {
    key: c,
    value: c
  }, lang === "en" && CAT_EN[c] ? CAT_EN[c] : "")))), field("name", t.f.name + " *", {
    autoFocus: isNew
  }), field("code", t.f.code), field("nameRs", t.f.nameRs), React.createElement("label", {
    className: "field"
  }, React.createElement("span", {
    className: "field-label"
  }, t.f.supplier), React.createElement("input", {
    className: "input",
    list: "sup-list",
    value: p.supplier ?? "",
    onChange: pickSupplier
  }), React.createElement("datalist", {
    id: "sup-list"
  }, sups.map(s => React.createElement("option", {
    key: s,
    value: s
  })))), field("contactName", t.f.contactName), field("phone", t.f.phone, {
    type: "tel",
    placeholder: "5XX XX XX XX"
  }), field("unit", t.f.size, {
    placeholder: "1 კგ"
  }), React.createElement("label", {
    className: "field"
  }, React.createElement("span", {
    className: "field-label"
  }, t.f.netSize), React.createElement("div", {
    className: "row"
  }, React.createElement("input", {
    className: "input",
    inputMode: "decimal",
    placeholder: "1.5",
    value: p.netSize === 0 ? "" : p.netSize ?? "",
    onChange: set("netSize")
  }), React.createElement("select", {
    className: "input",
    style: {
      width: 80
    },
    value: p.netUnit || NET_UNITS[0],
    onChange: set("netUnit")
  }, NET_UNITS.map(u => React.createElement("option", {
    key: u
  }, u))))), field("basePrice", t.f.price, {
    inputMode: "decimal"
  }), field("altSupplier", t.f.altSupplier), React.createElement("label", {
    className: "field span2"
  }, React.createElement("span", {
    className: "field-label"
  }, t.f.comment), React.createElement("input", {
    className: "input",
    value: p.comment ?? "",
    onChange: set("comment")
  }))), err && React.createElement("div", {
    className: "error-text"
  }, err), React.createElement("div", {
    className: "modal-actions"
  }, !isNew && React.createElement("button", {
    className: "btn-danger-outline",
    disabled: busy,
    onClick: remove
  }, t.delete), React.createElement("div", {
    className: "grow"
  }), React.createElement("button", {
    className: "btn-outline",
    onClick: onClose
  }, t.cancel), React.createElement("button", {
    className: "btn-dark",
    disabled: busy,
    onClick: save
  }, busy ? "…" : t.save))));
}
function SettingsModal({
  t,
  lang,
  setLang,
  settings,
  saveSettings,
  user,
  onLogout,
  onClose
}) {
  const [phone, setPhone] = useState(settings.accountantPhone || "");
  const [state, setState] = useState("");
  const [status, setStatus] = useState(null);
  useEffect(() => {
    api("/api/status").then(setStatus).catch(() => setStatus({}));
  }, []);
  const save = async () => {
    setState("saving");
    try {
      await saveSettings({
        accountantPhone: phone
      });
      setState("saved");
    } catch {
      setState("error");
    }
  };
  return React.createElement("div", {
    className: "modal-back",
    onMouseDown: e => e.target === e.currentTarget && onClose()
  }, React.createElement("div", {
    className: "card modal"
  }, React.createElement("div", {
    className: "modal-head"
  }, React.createElement("div", {
    className: "strong big"
  }, "⚙ ", t.settings), React.createElement("button", {
    className: "x-plain",
    onClick: onClose
  }, "×")), user && React.createElement(AccountSection, { t, user }), React.createElement("div", {
    className: "section-title"
  }, t.accountant), React.createElement("label", {
    className: "field-label"
  }, t.accountantPhone), React.createElement("div", {
    className: "row"
  }, React.createElement("input", {
    className: "input grow",
    type: "tel",
    placeholder: "5XX XX XX XX",
    "data-assist": "pricecheck.settings.accountant",
    value: phone,
    onChange: e => {
      setPhone(e.target.value);
      setState("");
    }
  }), React.createElement("button", {
    className: "btn-dark",
    onClick: save,
    disabled: state === "saving"
  }, t.save)), state === "saved" && React.createElement("div", {
    className: "ok-text"
  }, t.saved), state === "error" && React.createElement("div", {
    className: "error-text"
  }, t.saveFailed), React.createElement("div", {
    className: "small muted hint"
  }, t.accountantHint), React.createElement("div", {
    className: "section-title"
  }, t.language), React.createElement("div", {
    className: "segmented"
  }, React.createElement("button", {
    className: lang === "ka" ? "on" : "",
    onClick: () => setLang("ka")
  }, "ქართული"), React.createElement("button", {
    className: lang === "en" ? "on" : "",
    onClick: () => setLang("en")
  }, "English")), React.createElement("div", {
    className: "section-title"
  }, t.systemStatus), !status ? React.createElement("div", {
    className: "small muted"
  }, t.loading) : React.createElement("div", {
    className: "status-list"
  }, Object.entries(t.statusLabels).map(([k, label]) => React.createElement("div", {
    key: k,
    className: "status-row"
  }, React.createElement("span", null, label), React.createElement("span", {
    className: status[k] ? "ok-text" : "error-text"
  }, status[k] ? "✓" : "✗")))), React.createElement("div", {
    className: "section-title"
  }, t.botHelp), React.createElement("ul", {
    className: "help-list small"
  }, t.botHelpText.map((x, i) => React.createElement("li", {
    key: i
  }, x))), React.createElement("div", {
    className: "modal-actions"
  }, React.createElement("button", {
    className: "btn-danger-outline",
    onClick: onLogout
  }, t.logout), React.createElement("div", {
    className: "grow"
  }), React.createElement("button", {
    className: "btn-outline",
    onClick: onClose
  }, t.close))));
}
function App() {
  const [lang, setLangState] = useState(readLang);
  const t = T[lang];
  const setLang = l => {
    setLangState(l);
    try {
      localStorage.setItem("pc_lang", l);
    } catch {}
  };
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  useEffect(() => {
    const on = document.querySelector(".tabs .on"), row = on && on.parentElement;
    if (row) row.scrollLeft = on.offsetLeft - (row.clientWidth - on.offsetWidth) / 2;
  });
  const [session, setSession] = useState({
    loading: true,
    authed: false,
    passwordSet: true
  });
  const [tab, setTab] = useState(tabFromHash);
  const [products, setProducts] = useState([]);
  const [order, setOrder] = useState({
    items: []
  });
  const [log, setLog] = useState([]);
  const [settings, setSettings] = useState({
    accountantPhone: ""
  });
  const [sync, setSync] = useState("ok");
  const [loaded, setLoaded] = useState(false);
  const [modal, setModal] = useState(null);
  const [showSettings, setShowSettings] = useState(false);
  const checkSession = useCallback(async () => {
    try {
      const s = await api("/api/session");
      const me = s.authed ? await api("/api/me") : {};
      const user = me.user || null;
      setSession({
        loading: false,
        authed: !!s.authed && !user.mustChange,
        mustChange: !!user && user.mustChange,
        user,
        assistant: !!me.assistant,
        passwordSet: !!s.passwordSet
      });
    } catch {
      setSession({
        loading: false,
        authed: false,
        passwordSet: true
      });
    }
  }, []);
  useEffect(() => {
    checkSession();
  }, [checkSession]);
  const productsVersion = useRef(undefined);
  const guard = useCallback(async fn => {
    setSync("saving");
    try {
      const r = await fn();
      setSync("ok");
      return r;
    } catch (err) {
      if (err.status === 401) setSession(s => ({
        ...s,
        authed: false
      }));
      if (err.message === "must_change_password") checkSession();
      setSync("error");
      throw err;
    }
  }, []);
  useEffect(() => {
    if (window.TasksSide) window.TasksSide.show(session.authed, {
      lang
    });
  }, [session.authed, lang]);
  useEffect(() => {
    if (window.Assistant) window.Assistant.show(!!(session.authed && session.assistant), {
      lang,
      role: session.user ? session.user.role : ""
    });
  }, [session.authed, session.assistant, session.user, lang]);
  const loadAll = useCallback(async () => {
    const [p, o, l, s] = await guard(() => Promise.all([api("/api/base-prices"), api("/api/order"), api("/api/log"), api("/api/settings")]));
    setProducts(p.items || []);
    productsVersion.current = p.version;
    setOrder(o.order || {
      items: []
    });
    setLog(l.items || []);
    setSettings(s.settings || {});
    setLoaded(true);
  }, [guard]);
  const refresh = useCallback(async () => {
    try {
      const [o, l] = await Promise.all([api("/api/order"), api("/api/log")]);
      setOrder(o.order || {
        items: []
      });
      setLog(l.items || []);
      setSync("ok");
    } catch (err) {
      if (err.status === 401) setSession(s => ({
        ...s,
        authed: false
      }));else setSync("error");
    }
  }, []);
  useEffect(() => {
    if (!session.authed) return;
    loadAll().catch(() => {});
    const id = setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, 20000);
    const onVis = () => document.visibilityState === "visible" && refresh();
    document.addEventListener("visibilitychange", onVis);
    return () => {
      clearInterval(id);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [session.authed, loadAll, refresh]);
  useEffect(() => {
    const onHash = () => setTab(tabFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  const go = id => {
    if (window.Motion && id !== tab) Motion.go(() => ReactDOM.flushSync(() => setTab(id)));else setTab(id);
    history.replaceState(null, "", "#" + id);
    window.scrollTo(0, 0);
    if (id === "orders" || id === "mistakes" || id === "history") refresh();
  };
  useEffect(() => {
    // for the assistant (assistant.js): it may open the Settings window, never a button that saves or sends
    window.AppPage = {
      openView(tab, v) {
        if (v === "settings") setShowSettings(true);
        else if (tab === "storage") { storageAt = v; dispatchEvent(new Event("storage-view")); }
        else return false;
        return true;
      },
      close() { setModal(null); setShowSettings(false); dispatchEvent(new Event("close-windows")); }, // a window left open would cover the place
    };
  }, []);
  const takeProducts = r => {
    productsVersion.current = r.version;
    setProducts(r.items || []);
    return r.items || [];
  };
  // change(list) gives the new list. When somebody else saved the list meanwhile, the same change is made on their newest
  // list, unless they changed this very product: then the person decides (Conflict message in the window).
  const saveProducts = async (id, change) => {
    const send = list => guard(async () => takeProducts(await api("/api/base-prices", {
      items: change(list),
      version: productsVersion.current,
      page: PAGE_ID
    })));
    try {
      await send(products);
    } catch (err) {
      if (err.message !== "conflict") throw err;
      const newest = await guard(async () => takeProducts(await api("/api/base-prices")));
      const one = list => JSON.stringify(list.find(x => x.id === id));
      if (id && one(products) !== one(newest)) throw err;
      await send(newest);
    }
  };
  const saveProduct = async p => {
    await saveProducts(p.id, list => p.id && list.some(x => x.id === p.id) ? list.map(x => x.id === p.id ? p : x) : [...list, {
      ...p,
      id: list.reduce((m, x) => Math.max(m, x.id), 0) + 1
    }]);
    setModal(null);
  };
  const deleteProduct = async p => {
    await saveProducts(p.id, list => list.filter(x => x.id !== p.id));
    setModal(null);
  };
  const orderOps = async ops => {
    try {
      const r = await guard(() => api("/api/order", {
        ops
      }));
      setOrder(r.order);
      if (ops.some(o => o.op === "received")) refresh();
    } catch {}
  };
  const logAction = async (token, action) => {
    try {
      const r = await guard(() => api("/api/log/action", {
        token,
        action
      }));
      setLog(l => l.map(x => x.token === token ? r.item : x));
    } catch {}
  };
  const saveSettings = async s => {
    const r = await guard(() => api("/api/settings", {
      settings: s
    }));
    setSettings(r.settings);
  };
  const logout = async () => {
    try {
      await api("/api/logout", {});
    } catch {}
    setShowSettings(false);
    setSession(s => ({
      ...s,
      authed: false,
      mustChange: false,
      user: null
    }));
  };
  const newProduct = type => setModal({
    type,
    category: "",
    name: "",
    nameRs: "",
    code: "",
    supplier: "",
    contactName: "",
    phone: "",
    unit: "",
    basePrice: "",
    altSupplier: "",
    comment: ""
  });
  if (session.loading) return React.createElement("div", {
    className: "login-wrap"
  }, React.createElement("div", {
    className: "muted"
  }, t.loading));
  if (session.mustChange) {
    return React.createElement("div", { className: "login-wrap" }, React.createElement("div", { className: "card login" },
      React.createElement("div", { className: "strong big" }, t.pwTitle), React.createElement("p", { className: "pw-why" }, t.pwWhy),
      React.createElement(ChangePassword, { t, role: session.user.role, onDone: checkSession, onCancel: Object.assign(logout, { label: t.logout }) })));
  }
  if (!session.authed) {
    return React.createElement(Login, {
      t: t,
      lang: lang,
      setLang: setLang,
      passwordSet: session.passwordSet,
      onDone: checkSession
    });
  }
  const openMistakes = log.filter(r => r.status === "rejected").length;
  const badges = {
    orders: order.items.length,
    mistakes: openMistakes
  };
  return React.createElement(React.Fragment, null, React.createElement("header", {
    className: "bar"
  }, React.createElement("div", { className: "bar-row" },
    React.createElement("a", { className: "brand", href: "/" }, "Focacceria"),
    React.createElement("div", { className: "bar-r" },
      React.createElement("span", { className: "sync sync-" + sync }, t.sync[sync]),
      React.createElement("button", { className: "btn-ghost", onClick: () => setLang(lang === "ka" ? "en" : "ka") }, lang === "ka" ? "EN" : "ქა"),
      React.createElement("button", { className: "btn-ghost", onClick: () => setShowSettings(true), title: t.settings, "aria-label": t.settings }, "⚙"))),
    React.createElement("nav", { className: "tabs" }, TABS.map(id => React.createElement("button", {
      key: id,
      className: "tab" + (tab === id ? " on" : ""),
      onClick: () => go(id)
    }, tab === id && React.createElement("i", { className: "thumb" }), React.createElement("span", null, t.tabs[id]), badges[id] > 0 && React.createElement("span", {
      className: "badge"
    }, badges[id]))))),
  React.createElement("nav", { className: "switch" }, React.createElement("a", { href: "/" }, t.navMain), React.createElement("a", { href: "/dashboard/" }, t.navDashboard),
    React.createElement("a", { href: "/pricecheck", "aria-current": "page", onClick: e => { e.preventDefault(); go("products"); } }, "PriceCheck")),
  React.createElement("main", {
    className: "main"
  }, React.createElement("h1", { className: "page-title" }, t.tabs[tab]), !loaded ? React.createElement("div", {
    className: "card"
  }, React.createElement(Empty, null, t.loading)) : React.createElement(React.Fragment, null, tab === "products" && React.createElement(ProductsTab, {
    t: t,
    lang: lang,
    products: products,
    onEdit: p => setModal({
      ...p
    }),
    onAdd: newProduct
  }), tab === "semi" && React.createElement(SemiTab, {
    t: t,
    guard: guard
  }), tab === "distributors" && React.createElement(DistributorsTab, {
    t: t,
    products: products,
    onEdit: p => setModal({
      ...p
    })
  }), tab === "bazaar" && React.createElement(BazaarTab, {
    t: t,
    lang: lang,
    products: products,
    onEdit: p => setModal({
      ...p
    }),
    onAdd: newProduct
  }), tab === "orders" && React.createElement(OrdersTab, {
    t: t,
    lang: lang,
    products: products,
    order: order,
    orderOps: orderOps
  }), tab === "storage" && React.createElement(StorageTab, {
    t: t,
    guard: guard
  }), tab === "report" && React.createElement(ReportTab, {
    t: t,
    guard: guard
  }), tab === "mistakes" && React.createElement(MistakesTab, {
    t: t,
    log: log,
    logAction: logAction,
    refresh: refresh
  }), tab === "debts" && React.createElement(DebtsTab, {
    t: t
  }), tab === "history" && React.createElement(HistoryTab, {
    t: t,
    log: log,
    logAction: logAction,
    refresh: refresh
  }))), modal && React.createElement(ProductModal, {
    t: t,
    lang: lang,
    draft: modal,
    products: products,
    onSave: saveProduct,
    onDelete: deleteProduct,
    onClose: () => setModal(null)
  }), showSettings && React.createElement(SettingsModal, {
    t: t,
    lang: lang,
    setLang: setLang,
    settings: settings,
    saveSettings: saveSettings,
    user: session.user,
    onLogout: logout,
    onClose: () => setShowSettings(false)
  }));
}
ReactDOM.createRoot(document.getElementById("root")).render(React.createElement(App, null));