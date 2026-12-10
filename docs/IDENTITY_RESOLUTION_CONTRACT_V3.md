# عقد حل الهوية وربط القنوات — Jusoor V3

**الحالة:** واجهات وعقود واختبارات fake/in-memory فقط. لا مصادقة فعلية أو تكامل حي.  
**الفرع:** `jusoor-v3-development`

## مسار الثقة

1. يستقبل adapter القناة الرسالة ويستخرج platform/bot/actor context من بيانات النقل الموثقة، لا من نص الرسالة.
2. يمرر bearer token إلى `TokenVerifier` موثوق. يجب على التطبيق الإنتاجي التحقق تشفيرياً من التوقيع وissuer وaudience وexpiry وقيود المفاتيح؛ لا يوجد verifier افتراضي أو permissive هنا.
3. `MembershipRepository` يعيد عضويات subject الموثق فقط.
4. `ChannelBindingRepository` يبحث عن الربط الدقيق بين platform + bot/account + actor hash.
5. لا تنشأ `VerifiedIdentity` إلا عند تطابق subject والربط ووجود عضوية نشطة واحدة محددة.

## قواعد الرفض الافتراضي

- token غائب/غير صالح أو تعطل verifier: `invalid_token`.
- لا توجد عضوية: `no_membership`.
- أكثر من عضوية دون اختيار مؤسسة من سياق خادمي موثوق: `ambiguous_membership`.
- عضوية غير نشطة: `inactive_membership`.
- لا يوجد ربط نشط: `channel_not_bound`.
- اختلاف subject أو platform أو bot أو actor hash: `binding_mismatch`.
- لا تقبل القناة role أو organization أو subject كإثبات هوية.
- `selected_organization_ref` ليس من جسم الرسالة؛ يجب أن يأتي من جلسة موثقة/واجهة خادمية موثوقة.

## الخصوصية

- يخزن عقد الربط `actor_ref_hash` لا معرف القناة الخام. يجب إنتاجه في adapter موثوق باستخدام HMAC بمفتاح منفصل لكل بيئة/غرض، مع سياسة تدوير واحتفاظ.
- لا تسجل bearer tokens أو raw actor IDs أو بيانات الرسائل. هذا الكود لا ينشئ سجلات.
- لا تعاد claims أو أخطاء backend التفصيلية للعميل.

## ما لم ينفذ

- لا JWT cryptography أو Supabase Auth call أو SQL أو repository حقيقي.
- لا Telegram/LangBot runtime أو HTTP endpoint أو channel linking UI.
- لا تخزين دائم ولا rate limiting ولا token refresh ولا revocation feed.
- لا يثبت هذا العقد أمان المشروع أو صلاحية RLS الحالية.
- يجب أن تتحقق adapter الحقيقية من توقيع LangBot/القناة قبل تكوين ChannelContext، ويجب أن تكون repositories محمية server-side.
- لا توصل إلى مشروع Supabase الحالي. يلزم مشروع اختبار معزول، بيانات اصطناعية، وموافقة صريحة قبل أي تكامل أو تغيير.

## الاختبارات

الاختبارات تستخدم fake verifier وin-memory repositories فقط، وتغطي token rejection، membership selection, inactive membership, exact channel binding, bot/platform mismatch, spoofed claims, failure handling, وعدم تسريب token أو actor hash في النتيجة.
