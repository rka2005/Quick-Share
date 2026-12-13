
// Check whether the browser supports service workers
if ("serviceWorker" in navigator) {

    window.addEventListener("load", async () => {

        try {

            const registration =
                await navigator.serviceWorker.register("/sw.js");

            console.log(
                "QShare Service Worker registered successfully:",
                registration.scope
            );

        } catch (error) {

            console.error(
                "QShare Service Worker registration failed:",
                error
            );

        }

    });

}
