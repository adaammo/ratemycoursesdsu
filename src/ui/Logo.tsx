import Image from "next/image"
import Link from "next/link"
export default function Logo() {
    return (
        <Link
        href = "/"
        >
        <Image
            loading="eager"
            src="/ratemycourse-dark.svg"
            alt="RateMyCourse"
            width={180}
            height={38}
            className = "cursor-pointer"
        />
        </Link>
    )
}
