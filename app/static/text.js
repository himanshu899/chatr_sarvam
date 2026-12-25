// Every word the teacher sees or hears. {x} is filled in when shown.
export const LANGUAGES = { mr: "मराठी", hi: "हिन्दी", en: "English" };

const TEXT = {
  en: {
    speak: "Speak",
    stop: "Stop",
    not_heard: "Nothing was heard clearly. Tap the microphone and speak again.",
    no_mic: "Allow the microphone for this app, or type instead.",
    no_hearing: "Speaking is not working now. Check the internet, or type instead.",
    too_many_photos: "You have sent the most photos allowed today. The rest will be sent tomorrow.",
    try_demo: "Try the demo",
    demo_note: "This is a demo with made-up children. It is deleted after a day. Please do not add real children here.",
    sample_page: "Use a sample page",
    demo_full: "The demo has reached its limit for today. Please try again tomorrow.",
    class_progress: "Class progress",
    score: "First {before} of {size} right, now {after} of {size}",
    class_score: "First {before}% right, now {after}% (children: {n})",
    needs_help: "Needs practice: {names}",
    have_learnt: "Learnt: {names}",
    no_progress: "Nothing to show yet. Check a few pages of homework first.",
    help_progress: "This shows each topic for the whole class. The topic where most children need practice is at the top. It compares each child's first answers with their latest answers.",
    sign_in: "Sign in",
    sign_up: "New teacher",
    sign_out: "Sign out",
    teacher_name: "Your name",
    password: "Password",
    new_password: "Password (8 letters or more)",
    school_code: "School code",
    bad_sign_in: "Wrong name or password.",
    bad_code: "Wrong school code.",
    name_taken: "This name is taken. Add your surname or school.",
    too_many: "Too many tries. Wait 15 minutes.",
    help_sign_in: "Write your name and password, then tap Sign in. If you are new, tap New teacher and write the school code too.",
    waiting_sign_out: "{n} photos have not been sent yet. They stay on this phone and are sent after you sign in again.",
    my_class: "My class", back: "Back", listen: "Listen", child_name: "Child's name", class_n: "Class {n}", class: "Class",
    add_child: "Add child", add_a_child: "Add a child", first_child: "Add the first child to begin.",
    add_photo: "Add homework photo", practise_next: "Practise next", homework: "Homework", topics: "Topics",
    page_n: "Page {n}", all_learnt: "Every topic for this class is learnt.",
    practise: "Needs more practice", check_first: "Check this before: {topic}", new: "Next new topic",
    reading: "Reading…", ready: "Check answers", failed: "Could not read", checked: "Done", waiting: "Waiting for internet",
    refused: "This photo could not be used", learnt: "Learnt", weak: "Needs practice", unknown: "Not enough answers yet",
    reading_page: "Reading the page. This takes about 10 seconds. You can go back and add more photos.",
    question: "Question", child_wrote: "Child wrote", mark_this: "Please mark this one", right: "Right", wrong: "Wrong",
    wrong_should: "Wrong, should be {answer}", remove: "Remove", add_missed: "Add a missed question",
    save: "Everything matches the photo. Save", read_again: "Read the photo again", photo: "Homework photo",
    compare: "Compare each answer with the photo. The reader sometimes corrects a child's mistake. Tap the photo to zoom.",
    failed_help: "The photo could not be read. Try again, or type the answers yourself.",
    still_to_mark: "{n} still to mark. Tap right or wrong, or remove them.",
    saved_offline: "No internet. The photo is saved on this phone and will be sent when you open the app with internet.",
    no_load: "Could not load this. Check the internet and try again.", no_save: "Not saved. Check the internet and try again.",
    no_photo: "This photo could not be opened. Try another one.", no_voice: "Voice needs internet the first time.",
    help_class: "Tap a child's name to open their page. To add a child, write the name or tap the microphone and say it, choose the class and tap Add child.",
    help_student: "Tap the green button and take a photo of the homework. Below it is the topic to practise next.",
  },
  mr: {
    speak: "बोला",
    stop: "थांबवा",
    not_heard: "नीट ऐकू आले नाही. मायक्रोफोनवर दाबा आणि पुन्हा बोला.",
    no_mic: "या ॲपला मायक्रोफोन वापरण्याची परवानगी द्या, किंवा लिहा.",
    no_hearing: "आत्ता बोलून लिहिता येत नाही. इंटरनेट तपासा, किंवा लिहा.",
    too_many_photos: "आजची फोटोंची मर्यादा संपली आहे. उरलेले फोटो उद्या पाठवले जातील.",
    try_demo: "डेमो पहा",
    demo_note: "हा डेमो आहे आणि यातील मुले काल्पनिक आहेत. एका दिवसानंतर तो काढून टाकला जातो. इथे खऱ्या मुलांची माहिती भरू नका.",
    sample_page: "नमुना पान वापरा",
    demo_full: "आजची डेमोची मर्यादा संपली आहे. कृपया उद्या पुन्हा प्रयत्न करा.",
    class_progress: "वर्गाची प्रगती",
    score: "सुरुवातीला {size} पैकी {before} बरोबर, आता {size} पैकी {after}",
    class_score: "सुरुवातीला {before}% बरोबर, आता {after}% (मुले: {n})",
    needs_help: "सराव हवा: {names}",
    have_learnt: "शिकून झाले: {names}",
    no_progress: "अजून दाखवण्यासारखे काही नाही. आधी गृहपाठाची काही पाने तपासा.",
    help_progress: "इथे संपूर्ण वर्गाचा प्रत्येक विषय दिसतो. जास्त मुलांना सराव हवा असलेला विषय सर्वात वर आहे. प्रत्येक मुलाची सुरुवातीची उत्तरे आणि आताची उत्तरे यांची तुलना केली आहे.",
    sign_in: "साइन इन करा",
    sign_up: "नवीन शिक्षक",
    sign_out: "साइन आउट",
    teacher_name: "तुमचे नाव",
    password: "पासवर्ड",
    new_password: "पासवर्ड (किमान 8 अक्षरे)",
    school_code: "शाळेचा कोड",
    bad_sign_in: "नाव किंवा पासवर्ड चुकीचा आहे.",
    bad_code: "शाळेचा कोड चुकीचा आहे.",
    name_taken: "हे नाव आधीच वापरले आहे. आडनाव किंवा शाळेचे नाव जोडा.",
    too_many: "खूप वेळा प्रयत्न झाला. 15 मिनिटे थांबा.",
    help_sign_in: "तुमचे नाव आणि पासवर्ड लिहा आणि साइन इन करा हे बटण दाबा. तुम्ही नवीन असाल तर नवीन शिक्षक दाबा आणि शाळेचा कोडही लिहा.",
    waiting_sign_out: "{n} फोटो अजून पाठवले नाहीत. ते या फोनमध्ये राहतील आणि पुन्हा साइन इन केल्यावर पाठवले जातील.",
    my_class: "माझा वर्ग", back: "मागे", listen: "ऐका", child_name: "मुलाचे नाव", class_n: "इयत्ता {n}", class: "इयत्ता",
    add_child: "नाव जोडा", add_a_child: "नवीन मूल जोडा", first_child: "सुरुवात करण्यासाठी पहिल्या मुलाचे नाव जोडा.",
    add_photo: "गृहपाठाचा फोटो जोडा", practise_next: "पुढचा सराव", homework: "गृहपाठ", topics: "विषय",
    page_n: "पान {n}", all_learnt: "या इयत्तेचे सर्व विषय शिकून झाले आहेत.",
    practise: "अजून सराव हवा", check_first: "याआधी हे तपासा: {topic}", new: "पुढचा नवीन विषय",
    reading: "वाचत आहे…", ready: "उत्तरे तपासा", failed: "वाचता आले नाही", checked: "झाले", waiting: "इंटरनेटची वाट पाहत आहे",
    refused: "हा फोटो वापरता आला नाही", learnt: "शिकून झाले", weak: "सराव हवा", unknown: "अजून पुरेशी उत्तरे नाहीत",
    reading_page: "पान वाचत आहे. साधारण 10 सेकंद लागतात. तुम्ही मागे जाऊन आणखी फोटो जोडू शकता.",
    question: "प्रश्न", child_wrote: "मुलाने लिहिले", mark_this: "हे तुम्ही तपासा", right: "बरोबर", wrong: "चूक",
    wrong_should: "चूक, बरोबर उत्तर {answer}", remove: "काढून टाका", add_missed: "राहिलेला प्रश्न जोडा",
    save: "सर्व फोटोप्रमाणे आहे. जतन करा", read_again: "फोटो पुन्हा वाचा", photo: "गृहपाठाचा फोटो",
    compare: "प्रत्येक उत्तर फोटोशी जुळवून पहा. कधी कधी मुलाची चूक आपोआप सुधारली जाते. फोटो मोठा करण्यासाठी त्यावर दाबा.",
    failed_help: "फोटो वाचता आला नाही. पुन्हा प्रयत्न करा किंवा उत्तरे स्वतः लिहा.",
    still_to_mark: "{n} उत्तरे तपासायची राहिली आहेत. बरोबर किंवा चूक दाबा, किंवा काढून टाका.",
    saved_offline: "इंटरनेट नाही. फोटो या फोनमध्ये ठेवला आहे. इंटरनेट असताना ॲप उघडल्यावर तो पाठवला जाईल.",
    no_load: "हे उघडता आले नाही. इंटरनेट तपासा आणि पुन्हा प्रयत्न करा.", no_save: "जतन झाले नाही. इंटरनेट तपासा आणि पुन्हा प्रयत्न करा.",
    no_photo: "हा फोटो उघडता आला नाही. दुसरा फोटो घ्या.", no_voice: "पहिल्यांदा ऐकण्यासाठी इंटरनेट लागते.",
    help_class: "मुलाचे पान उघडण्यासाठी त्याच्या नावावर दाबा. नवीन मूल जोडण्यासाठी नाव लिहा किंवा मायक्रोफोनवर दाबून बोला, इयत्ता निवडा आणि नाव जोडा हे बटण दाबा.",
    help_student: "हिरवे बटण दाबा आणि गृहपाठाचा फोटो काढा. त्याखाली पुढे कशाचा सराव करायचा ते दिले आहे.",
  },
  hi: {
    speak: "बोलें",
    stop: "रोकें",
    not_heard: "ठीक से सुनाई नहीं दिया। माइक दबाएँ और फिर से बोलें।",
    no_mic: "इस ऐप को माइक इस्तेमाल करने की अनुमति दें, या लिखें।",
    no_hearing: "अभी बोलकर लिखना काम नहीं कर रहा है। इंटरनेट देखें, या लिखें।",
    too_many_photos: "आज की फोटो सीमा पूरी हो गई है। बाकी फोटो कल भेजी जाएँगी।",
    try_demo: "डेमो देखें",
    demo_note: "यह डेमो है और इसके बच्चे काल्पनिक हैं। एक दिन बाद इसे हटा दिया जाता है। यहाँ असली बच्चों की जानकारी न डालें।",
    sample_page: "नमूना पन्ना इस्तेमाल करें",
    demo_full: "आज की डेमो सीमा पूरी हो गई है। कृपया कल फिर कोशिश करें।",
    class_progress: "कक्षा की प्रगति",
    score: "शुरू में {size} में से {before} सही, अब {size} में से {after}",
    class_score: "शुरू में {before}% सही, अब {after}% (बच्चे: {n})",
    needs_help: "अभ्यास चाहिए: {names}",
    have_learnt: "सीख लिया: {names}",
    no_progress: "अभी दिखाने को कुछ नहीं है। पहले होमवर्क के कुछ पन्ने जाँचें।",
    help_progress: "यहाँ पूरी कक्षा का हर विषय दिखता है। जिस विषय में सबसे ज़्यादा बच्चों को अभ्यास चाहिए, वह सबसे ऊपर है। हर बच्चे के शुरू के उत्तरों की तुलना अब के उत्तरों से की गई है।",
    sign_in: "साइन इन करें",
    sign_up: "नए शिक्षक",
    sign_out: "साइन आउट",
    teacher_name: "आपका नाम",
    password: "पासवर्ड",
    new_password: "पासवर्ड (कम से कम 8 अक्षर)",
    school_code: "स्कूल का कोड",
    bad_sign_in: "नाम या पासवर्ड गलत है।",
    bad_code: "स्कूल का कोड गलत है।",
    name_taken: "यह नाम पहले से है। उपनाम या स्कूल का नाम जोड़ें।",
    too_many: "बहुत बार कोशिश हुई। 15 मिनट रुकें।",
    help_sign_in: "अपना नाम और पासवर्ड लिखें और साइन इन करें दबाएँ। आप नए हैं तो नए शिक्षक दबाएँ और स्कूल का कोड भी लिखें।",
    waiting_sign_out: "{n} फोटो अभी भेजी नहीं गई हैं। वे इस फ़ोन में रहेंगी और फिर से साइन इन करने पर भेजी जाएँगी।",
    my_class: "मेरी कक्षा", back: "पीछे", listen: "सुनें", child_name: "बच्चे का नाम", class_n: "कक्षा {n}", class: "कक्षा",
    add_child: "नाम जोड़ें", add_a_child: "नया बच्चा जोड़ें", first_child: "शुरू करने के लिए पहले बच्चे का नाम जोड़ें।",
    add_photo: "होमवर्क की फोटो जोड़ें", practise_next: "अगला अभ्यास", homework: "होमवर्क", topics: "विषय",
    page_n: "पन्ना {n}", all_learnt: "इस कक्षा के सभी विषय सीख लिए हैं।",
    practise: "और अभ्यास चाहिए", check_first: "इससे पहले यह जाँचें: {topic}", new: "अगला नया विषय",
    reading: "पढ़ रहे हैं…", ready: "उत्तर जाँचें", failed: "पढ़ा नहीं जा सका", checked: "हो गया", waiting: "इंटरनेट का इंतज़ार",
    refused: "यह फोटो काम नहीं आई", learnt: "सीख लिया", weak: "अभ्यास चाहिए", unknown: "अभी पर्याप्त उत्तर नहीं हैं",
    reading_page: "पन्ना पढ़ा जा रहा है। लगभग 10 सेकंड लगते हैं। आप पीछे जाकर और फोटो जोड़ सकते हैं।",
    question: "सवाल", child_wrote: "बच्चे ने लिखा", mark_this: "इसे आप जाँचें", right: "सही", wrong: "गलत",
    wrong_should: "गलत, सही उत्तर {answer}", remove: "हटाएँ", add_missed: "छूटा हुआ सवाल जोड़ें",
    save: "सब फोटो जैसा है। सेव करें", read_again: "फोटो फिर से पढ़ें", photo: "होमवर्क की फोटो",
    compare: "हर उत्तर को फोटो से मिलाएँ। कभी-कभी बच्चे की गलती अपने आप ठीक हो जाती है। फोटो बड़ी करने के लिए उस पर दबाएँ।",
    failed_help: "फोटो पढ़ी नहीं जा सकी। फिर कोशिश करें या उत्तर खुद लिखें।",
    still_to_mark: "{n} उत्तर जाँचने बाकी हैं। सही या गलत दबाएँ, या उन्हें हटाएँ।",
    saved_offline: "इंटरनेट नहीं है। फोटो इस फ़ोन में रखी है। इंटरनेट होने पर ऐप खोलते ही भेज दी जाएगी।",
    no_load: "यह खुल नहीं सका। इंटरनेट देखें और फिर कोशिश करें।", no_save: "सेव नहीं हुआ। इंटरनेट देखें और फिर कोशिश करें।",
    no_photo: "यह फोटो खुल नहीं सकी। दूसरी फोटो लें।", no_voice: "पहली बार सुनने के लिए इंटरनेट चाहिए।",
    help_class: "बच्चे का पन्ना खोलने के लिए उसके नाम पर दबाएँ। नया बच्चा जोड़ने के लिए नाम लिखें या माइक दबाकर बोलें, कक्षा चुनें और नाम जोड़ें दबाएँ।",
    help_student: "हरा बटन दबाएँ और होमवर्क की फोटो लें। उसके नीचे लिखा है कि आगे किसका अभ्यास करना है।",
  },
};

const TOPICS = {
  mr: {
    compare_whole: "संख्यांची तुलना आणि क्रम", add_basic: "बिनहातच्याची बेरीज", sub_basic: "बिनहातच्याची वजाबाकी",
    add_carry: "हातच्याची बेरीज", sub_borrow: "हातच्याची वजाबाकी", mul_tables: "पाढे", div_facts: "पाढ्यांवरून भागाकार",
    mul_multi: "मोठ्या संख्यांचा गुणाकार", div_long: "मोठा भागाकार", frac_same: "समान छेदाचे अपूर्णांक",
    compare_frac: "अपूर्णांकांची तुलना", frac_diff: "भिन्न छेदाचे अपूर्णांक", frac_mixed: "कंसातील अपूर्णांक",
  },
  hi: {
    compare_whole: "संख्याओं की तुलना और क्रम", add_basic: "बिना हासिल का जोड़", sub_basic: "बिना उधार का घटाव",
    add_carry: "हासिल वाला जोड़", sub_borrow: "उधार वाला घटाव", mul_tables: "पहाड़े", div_facts: "पहाड़ों से भाग",
    mul_multi: "बड़ी संख्याओं का गुणा", div_long: "लंबा भाग", frac_same: "समान हर वाली भिन्न",
    compare_frac: "भिन्नों की तुलना", frac_diff: "अलग हर वाली भिन्न", frac_mixed: "कोष्ठक वाली भिन्न",
  },
  en: {
    compare_whole: "Comparing and ordering whole numbers", add_basic: "Addition without carrying",
    sub_basic: "Subtraction without borrowing", add_carry: "Addition with carrying", sub_borrow: "Subtraction with borrowing",
    mul_tables: "Multiplication tables", div_facts: "Division using tables", mul_multi: "Multiplying larger numbers",
    div_long: "Long division", frac_same: "Fractions with the same denominator", compare_frac: "Comparing fractions",
    frac_diff: "Fractions with different denominators", frac_mixed: "Fraction sums with brackets",
  },
};

const SPOKEN = {
  mr: { "+": "अधिक", "-": "वजा", "×": "गुणिले", "÷": "भागिले", over: "छेद", sum: "{q} किती?", compare: "{a} आणि {b} यांपैकी कोणती संख्या मोठी आहे?" },
  hi: { "+": "जमा", "-": "घटा", "×": "गुणा", "÷": "भाग", over: "बटा", sum: "{q} कितना होता है?", compare: "{a} और {b} में से कौन सी संख्या बड़ी है?" },
  en: { "+": "plus", "-": "minus", "×": "times", "÷": "divided by", over: "over", sum: "What is {q}?", compare: "Which is bigger, {a} or {b}?" },
};

let saved = null;
try { saved = localStorage.getItem("language"); } catch { /* storage is off */ }
export let language = saved in LANGUAGES ? saved : "mr";

export function setLanguage(code) {
  language = code;
  document.documentElement.lang = code;
  try { localStorage.setItem("language", code); } catch { /* it just will not be remembered */ }
}

function fill(text, values) {
  return text.replace(/\{(\w+)\}/g, (_, key) => values[key]);
}

export const t = (key, values = {}) => fill(TEXT[language][key], values);
export const topic = (id) => TOPICS[language][id];

// How to say a practice question, or null when brackets make it unclear aloud.
export function spoken(question) {
  if (question.includes("(")) return null;
  const words = SPOKEN[language];
  const say = (part) => part.trim()
    .replace(/\d{4,}/g, (n) => Number(n).toLocaleString("en-IN")) // without a comma it is read digit by digit
    .replace(/(\d+)\/(\d+)/g, `$1 ${words.over} $2`)
    .replace(/ ([+\-×÷]) /g, (_, sign) => ` ${words[sign]} `);
  if (question.includes("□")) {
    const [a, b] = question.split("□").map(say);
    return fill(words.compare, { a, b });
  }
  return fill(words.sum, { q: say(question) });
}
